"""Themo integration for Home Assistant.

This module provides support for Themo devices within Home Assistant.
"""

from datetime import timedelta
import logging

import httpx
import pythemo
from pythemo.client import ThemoClient

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)
DOMAIN = "themo"

SCAN_INTERVAL = timedelta(minutes=2)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up the Themo component."""
    username = config_entry.data[CONF_USERNAME]
    password = config_entry.data[CONF_PASSWORD]

    # Dedicated client, created off the event loop: whatever pythemo version is
    # loaded can neither poison HA's shared client nor trigger blocking-call
    # warnings here.
    _LOGGER.info(
        "Using pythemo library version %s",
        getattr(pythemo, "__version__", "unknown (pre-0.3.3)"),
    )
    http_client = await hass.async_add_executor_job(httpx.AsyncClient)
    themo_client = ThemoClient(
        username,
        password,
        client=http_client,
    )
    await themo_client.authenticate()
    devices = await themo_client.get_all_devices()

    async def async_update_data() -> list:
        """Fetch data from API endpoint."""
        for device in devices:
            try:
                await device.update_state()
            except httpx.ConnectTimeout:
                _LOGGER.warning("Timeout while updating device state: %s", device.name)
        return devices

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="themo_device_update",
        update_method=async_update_data,
        update_interval=SCAN_INTERVAL,
    )

    # Fetch initial data so we have data when entities subscribe
    await coordinator.async_refresh()
    hass.data[DOMAIN] = {
        "devices": devices,
        "coordinator": coordinator,
        "http_client": http_client,
    }
    await hass.config_entries.async_forward_entry_setups(
        config_entry, [Platform.LIGHT, Platform.CLIMATE, Platform.SENSOR]
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, [Platform.LIGHT, Platform.CLIMATE, Platform.SENSOR]
    )
    if unload_ok:
        http_client = hass.data.get(DOMAIN, {}).get("http_client")
        if http_client is not None:
            await http_client.aclose()
        hass.data[DOMAIN] = {}
    return unload_ok
