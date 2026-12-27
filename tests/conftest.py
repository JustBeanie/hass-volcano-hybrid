"""Fixtures for the Volcano Hybrid tests."""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from bleak.exc import BleakCharacteristicNotFoundError, BleakError
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.storzandbickel_ble.const import (
    CONF_AUTO_CONNECT_DELAY,
    CONF_FAN_ON_CONNECT,
    CONF_INITIAL_TEMP,
    CONF_MAC_ADDRESS,
    DOMAIN,
    LEGACY_DOMAIN,
)
from custom_components.storzandbickel_ble.volcano import (
    CHAR_AUTO_OFF_SETTING,
    CHAR_BLE_FIRMWARE,
    CHAR_BRIGHTNESS,
    CHAR_CURRENT_TEMP,
    CHAR_FAN_OFF,
    CHAR_FAN_ON,
    CHAR_FIRMWARE,
    CHAR_HEAT_OFF,
    CHAR_HEAT_ON,
    CHAR_HISTORY1,
    CHAR_HISTORY2,
    CHAR_HOURS_OF_OPERATION,
    CHAR_MINUTES_OF_OPERATION,
    CHAR_REGISTER2,
    CHAR_REGISTER3,
    CHAR_REGISTER4,
    CHAR_SERIAL_NUMBER,
    CHAR_STATUS_REGISTER,
    CHAR_TARGET_TEMP,
    MASK_FAN,
    MASK_HEATER,
    REGISTER_SET_FLAG,
    WRITABLE_REGISTERS,
)

ADDRESS = "AA:BB:CC:DD:EE:FF"
FORMATTED_MAC = "aa:bb:cc:dd:ee:ff"
DEVICE_NAME = "S&B VOLCANO H"
STORZ_BICKEL_MANUFACTURER_ID = 1736

# Wire values captured from a real Volcano Hybrid (firmware V01.03.00.00).
RAW_CURRENT_TEMP_IDLE = bytes.fromhex("4cffffff")  # -18.0 C sentinel
RAW_CURRENT_TEMP_HOT = bytes.fromhex("02080000")  # 205.0 C
RAW_TARGET_TEMP = bytes.fromhex("02080000")  # 205.0 C
RAW_STATUS_IDLE = bytes.fromhex("00000000")
RAW_STATUS_HEATING = bytes.fromhex("23000000")  # heater bit set
RAW_STATUS_FAN_AND_HEAT = bytes.fromhex("2328")  # fan + heater, high byte 0x28
RAW_HISTORY_EMPTY = b"0000000000000000"  # eight empty log slots


def make_ble_device(address: str = ADDRESS, name: str = DEVICE_NAME) -> BLEDevice:
    """Build a BLEDevice for tests."""
    return BLEDevice(address, name, {})


def make_service_info(
    address: str = ADDRESS,
    name: str = DEVICE_NAME,
    connectable: bool = True,
) -> BluetoothServiceInfoBleak:
    """Build a BluetoothServiceInfoBleak for tests."""
    manufacturer_data = {STORZ_BICKEL_MANUFACTURER_ID: b"\x01"}
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-60,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[],
        source="local",
        device=make_ble_device(address, name),
        advertisement=AdvertisementData(
            local_name=name,
            manufacturer_data=manufacturer_data,
            service_data={},
            service_uuids=[],
            tx_power=-127,
            rssi=-60,
            platform_data=(),
        ),
        connectable=connectable,
        time=0.0,
        tx_power=-127,
    )


SERVICE_INFO = make_service_info()
NOT_VOLCANO_SERVICE_INFO = make_service_info(
    address="11:22:33:44:55:66", name="Some Other Thing"
)


DEFAULT_READS: dict[str, bytes] = {
    CHAR_CURRENT_TEMP: RAW_CURRENT_TEMP_IDLE,
    CHAR_TARGET_TEMP: RAW_TARGET_TEMP,
    CHAR_STATUS_REGISTER: RAW_STATUS_IDLE,
    CHAR_BRIGHTNESS: bytes.fromhex("4600"),  # 70 %
    CHAR_SERIAL_NUMBER: b"VH38NHG700",
    CHAR_BLE_FIRMWARE: b"V01.00.00.00",
    CHAR_FIRMWARE: b"V01.03.00.00",
    CHAR_HOURS_OF_OPERATION: (2721).to_bytes(2, "little"),
    CHAR_MINUTES_OF_OPERATION: (14).to_bytes(2, "little"),
    CHAR_AUTO_OFF_SETTING: (1200).to_bytes(2, "little"),  # 20 minutes
    # Celsius, display on while cooling, vibration on: every setting bit clear.
    CHAR_REGISTER2: bytes.fromhex("00000000"),
    CHAR_REGISTER3: bytes.fromhex("00000000"),
    CHAR_REGISTER4: bytes.fromhex("00000000"),
    # Register 5 is left out: the integration must cope with a device without it.
    CHAR_HISTORY1: RAW_HISTORY_EMPTY,
    CHAR_HISTORY2: RAW_HISTORY_EMPTY,
}


class FakeBleakClient:
    """A stand-in for a connected BleakClient."""

    def __init__(self, reads: dict[str, bytes] | None = None) -> None:
        """Initialize with a characteristic map."""
        self.reads = dict(DEFAULT_READS if reads is None else reads)
        self.writes: list[tuple[str, bytes]] = []
        # What each write asked for, and characteristics with other properties.
        self.acknowledged: list[bool] = []
        self.properties: dict[str, list[str]] = {}
        self.is_connected = True
        self.notify_callbacks: dict[str, object] = {}
        self.caches_cleared = 0
        # Characteristics the resolved service table lacks, and what it lacks
        # once the cache is cleared and GATT rediscovered.
        self.missing: set[str] = set()
        self.missing_after_rediscovery: set[str] = set()

    @property
    def services(self) -> FakeBleakClient:
        """Stand in for the service collection; only lookups are needed."""
        return self

    def __iter__(self) -> Iterator[SimpleNamespace]:
        """List the served characteristics the way a service collection does."""
        yield SimpleNamespace(
            uuid="service",
            characteristics=[
                SimpleNamespace(uuid=uuid, properties=["write", "read"])
                for uuid in self.reads
                if uuid not in self.missing
            ],
        )

    def get_characteristic(self, uuid: str) -> object | None:
        """Resolve a characteristic the way BleakGATTServiceCollection does."""
        if uuid in self.missing:
            return None
        return SimpleNamespace(
            uuid=uuid, properties=self.properties.get(uuid, ["write", "read"])
        )

    async def read_gatt_char(self, uuid: str) -> bytes:
        """Return the canned value, or fail the way bleak does."""
        if uuid in self.missing:
            raise BleakCharacteristicNotFoundError(uuid)
        if uuid not in self.reads:
            raise BleakError(f"Characteristic {uuid} was not found")
        return self.reads[uuid]

    async def write_gatt_char(
        self, uuid: str, data: bytes, response: bool = True
    ) -> None:
        """Record a write and reflect it back, the way the device would."""
        if uuid in self.missing:
            raise BleakCharacteristicNotFoundError(uuid)
        self.writes.append((uuid, bytes(data)))
        self.acknowledged.append(response)

        if uuid in (CHAR_TARGET_TEMP, CHAR_BRIGHTNESS, CHAR_AUTO_OFF_SETTING):
            self.reads[uuid] = bytes(data)
            return

        if uuid in WRITABLE_REGISTERS:
            # The set/clear word: mask | 0x10000 sets bits, the mask clears them.
            word = int.from_bytes(data, "little")
            mask = word & 0xFFFF
            register = int.from_bytes(self.reads[uuid][:2], "little")
            register = register | mask if word & REGISTER_SET_FLAG else register & ~mask
            self.reads[uuid] = register.to_bytes(4, "little")
            return

        status = int.from_bytes(self.reads[CHAR_STATUS_REGISTER][:2], "little")
        if uuid == CHAR_HEAT_ON:
            status |= MASK_HEATER
        elif uuid == CHAR_HEAT_OFF:
            status &= ~MASK_HEATER
        elif uuid == CHAR_FAN_ON:
            status |= MASK_FAN
        elif uuid == CHAR_FAN_OFF:
            status &= ~MASK_FAN
        else:
            self.reads[uuid] = bytes(data)
            return
        self.reads[CHAR_STATUS_REGISTER] = status.to_bytes(2, "little")

    async def start_notify(self, uuid: str, callback: object) -> None:
        """Record a notification subscription."""
        self.notify_callbacks[uuid] = callback

    async def stop_notify(self, uuid: str) -> None:
        """Drop a notification subscription."""
        self.notify_callbacks.pop(uuid, None)

    async def clear_cache(self) -> bool:
        """Record that the cached service table was thrown away."""
        self.caches_cleared += 1
        self.missing = set(self.missing_after_rediscovery)
        return True

    async def disconnect(self) -> None:
        """Mark the client as disconnected."""
        self.is_connected = False


@contextmanager
def out_of_range() -> Generator[None]:
    """Have no adapter or proxy hear the device, at setup or in a poll."""
    module = "custom_components.storzandbickel_ble"
    lookup = "async_ble_device_from_address"
    with (
        patch(f"{module}.{lookup}", return_value=None),
        patch(f"{module}.coordinator.{lookup}", return_value=None),
    ):
        yield


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading of the custom integration in every test."""
    return


@pytest.fixture(autouse=True)
def no_off_confirm_wait() -> Generator[None]:
    """Check an off command straight away instead of a second later."""
    with patch("custom_components.storzandbickel_ble.volcano.OFF_CONFIRM_DELAY", 0):
        yield


@pytest.fixture(autouse=True)
def no_setting_retry_wait() -> Generator[None]:
    """Read a setting back again straight away instead of half a second later."""
    with patch(
        "custom_components.storzandbickel_ble.ble_device.SETTING_RETRY_DELAY", 0
    ):
        yield


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, mock_bluetooth: MagicMock, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Return a fully set up config entry."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
def fake_client() -> FakeBleakClient:
    """Return the fake BLE client used by the connection mock."""
    return FakeBleakClient()


@pytest.fixture
def mock_establish_connection(
    fake_client: FakeBleakClient,
) -> Generator[AsyncMock]:
    """Patch bleak_retry_connector so no real BLE traffic happens."""

    async def _establish(*_args: object, **_kwargs: object) -> FakeBleakClient:
        """Hand back a *connected* client, the way a real connect does.

        This is what makes recovery visible in tests: a link that was torn down
        and rebuilt has to come back usable.
        """
        fake_client.is_connected = True
        return fake_client

    with patch(
        "custom_components.storzandbickel_ble.ble_device.establish_connection",
        AsyncMock(side_effect=_establish),
    ) as mock:
        yield mock


@pytest.fixture
def bluetooth_callbacks() -> list[Callable[..., None]]:
    """Collect the callbacks the integration registers with the manager."""
    return []


@pytest.fixture
def mock_bluetooth(
    enable_bluetooth: None,
    mock_establish_connection: AsyncMock,
    bluetooth_callbacks: list[Callable[..., None]],
) -> Generator[MagicMock]:
    """Make the device visible to every module that looks it up."""
    ble_device = make_ble_device()

    def _register_callback(
        _hass: object, callback: Callable[..., None], _matcher: object, _mode: object
    ) -> Callable[[], None]:
        """Record the callback so tests can invoke it the way the manager does."""
        bluetooth_callbacks.append(callback)
        return lambda: None

    with (
        patch(
            "custom_components.storzandbickel_ble.async_ble_device_from_address",
            return_value=ble_device,
        ),
        patch(
            "custom_components.storzandbickel_ble.config_flow.async_ble_device_from_address",
            return_value=ble_device,
        ),
        patch(
            "custom_components.storzandbickel_ble.coordinator."
            "async_ble_device_from_address",
            return_value=ble_device,
        ),
        patch(
            "custom_components.storzandbickel_ble.async_register_callback",
            _register_callback,
        ),
        patch(
            "custom_components.storzandbickel_ble.config_flow.async_discovered_service_info",
            return_value=[SERVICE_INFO],
        ) as discovered,
    ):
        yield discovered


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a current-version config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=DEVICE_NAME,
        version=1,
        unique_id=FORMATTED_MAC,
        data={CONF_ADDRESS: ADDRESS},
        # Connect on an advertisement straight away; the delayed path has its
        # own tests.
        options={CONF_FAN_ON_CONNECT: False, CONF_AUTO_CONNECT_DELAY: 0.0},
    )


@pytest.fixture
def legacy_v3_entry() -> MockConfigEntry:
    """Return a 3.x entry left behind under the pre-rename domain."""
    return MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title=DEVICE_NAME,
        version=3,
        unique_id=FORMATTED_MAC,
        data={CONF_ADDRESS: ADDRESS},
        options={CONF_FAN_ON_CONNECT: True, CONF_INITIAL_TEMP: 180},
    )


@pytest.fixture
def legacy_v2_entry() -> MockConfigEntry:
    """Return a version 2 old-domain entry, behavior settings still in data."""
    return MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title=DEVICE_NAME,
        version=2,
        unique_id=FORMATTED_MAC,
        data={
            CONF_ADDRESS: ADDRESS,
            CONF_FAN_ON_CONNECT: True,
            CONF_INITIAL_TEMP: 180,
        },
    )


@pytest.fixture
def legacy_v1_entry() -> MockConfigEntry:
    """Return a version 1 old-domain entry, as created before the rewrite."""
    return MockConfigEntry(
        domain=LEGACY_DOMAIN,
        title=DEVICE_NAME,
        version=1,
        unique_id=ADDRESS,
        data={CONF_MAC_ADDRESS: ADDRESS, "name": DEVICE_NAME, CONF_INITIAL_TEMP: None},
    )
