"""Sensor platform for TrueAchievements."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_COMPLETED_GAMES,
    ATTR_COMPLETION_PCT,
    ATTR_GAMERSCORE,
    ATTR_LOST_COMPLETIONS,
    ATTR_TA_SCORE,
    ATTR_TOTAL_ACHIEVEMENTS,
    ATTR_TOTAL_GAMES,
    CONF_NOW_PLAYING_ENTITY,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .coordinator import TrueAchievementsCoordinator

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class TrueAchievementsSensorDescription(SensorEntityDescription):
    """Description for TrueAchievements sensors."""

    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


# Numeric sensors definition
SENSOR_TYPES: tuple[TrueAchievementsSensorDescription, ...] = (
    TrueAchievementsSensorDescription(
        key=ATTR_GAMERSCORE,
        translation_key=ATTR_GAMERSCORE,
        icon="mdi:alpha-g-circle",
        native_unit_of_measurement="G",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.get(ATTR_GAMERSCORE),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_TA_SCORE,
        translation_key=ATTR_TA_SCORE,
        icon="mdi:star-circle",
        native_unit_of_measurement="TA",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.get(ATTR_TA_SCORE),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_TOTAL_GAMES,
        translation_key=ATTR_TOTAL_GAMES,
        icon="mdi:controller",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get(ATTR_TOTAL_GAMES),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_TOTAL_ACHIEVEMENTS,
        translation_key=ATTR_TOTAL_ACHIEVEMENTS,
        icon="mdi:trophy-variant",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.get(ATTR_TOTAL_ACHIEVEMENTS),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_COMPLETED_GAMES,
        translation_key=ATTR_COMPLETED_GAMES,
        icon="mdi:trophy",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get(ATTR_COMPLETED_GAMES),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_COMPLETION_PCT,
        translation_key=ATTR_COMPLETION_PCT,
        icon="mdi:percent",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get(ATTR_COMPLETION_PCT),
    ),
    TrueAchievementsSensorDescription(
        key=ATTR_LOST_COMPLETIONS,
        translation_key=ATTR_LOST_COMPLETIONS,
        icon="mdi:trophy-broken",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.get(ATTR_LOST_COMPLETIONS) or []),
        attrs_fn=lambda data: {
            "games": [
                {k: v for k, v in game.items() if k != "key"}
                for game in data.get(ATTR_LOST_COMPLETIONS) or []
            ],
            "game_names": [
                game["name"] for game in data.get(ATTR_LOST_COMPLETIONS) or []
            ],
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the TrueAchievements sensor platform."""
    coordinator: TrueAchievementsCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = []

    for description in SENSOR_TYPES:
        entities.append(TrueAchievementsSensor(coordinator, description))

    now_playing_source = entry.options.get(
        CONF_NOW_PLAYING_ENTITY, entry.data.get(CONF_NOW_PLAYING_ENTITY)
    )

    if now_playing_source:
        _LOGGER.debug(
            "Xbox entity found: %s. Adding Now Playing sensor.", now_playing_source
        )
        entities.append(TANowPlayingSensor(coordinator))
    else:
        _LOGGER.info("No Xbox entity selected. Now Playing sensor will not be created.")

    async_add_entities(entities)


class TrueAchievementsSensor(
    CoordinatorEntity["TrueAchievementsCoordinator"], SensorEntity
):
    """General TrueAchievements sensor representation."""

    entity_description: TrueAchievementsSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TrueAchievementsCoordinator,
        description: TrueAchievementsSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"ta_{coordinator.gamer_id}_{description.key}"
        self._attr_translation_key = description.translation_key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.gamer_id)},
            name=f"TrueAchievements ({coordinator.gamer_tag})",
        )

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the extra attributes, for the sensors that have some."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class TANowPlayingSensor(
    CoordinatorEntity["TrueAchievementsCoordinator"], SensorEntity
):
    """Now Playing sensor with game image and platform details."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TrueAchievementsCoordinator) -> None:
        """Initialize the Now Playing sensor."""
        super().__init__(coordinator)
        self._attr_translation_key = "now_playing"
        self._attr_unique_id = f"ta_{coordinator.gamer_id}_now_playing"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.gamer_id)},
            name=f"TrueAchievements ({coordinator.gamer_tag})",
        )

    async def async_added_to_hass(self) -> None:
        """Follow the Xbox image entity, whose access token changes regularly."""
        await super().async_added_to_hass()
        image_entity = self.coordinator.now_playing_image_entity_id()
        if image_entity:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [image_entity], self._handle_image_change
                )
            )

    @callback
    def _handle_image_change(self, _event: Event[EventStateChangedData]) -> None:
        """Refresh the picture when the Xbox image entity gets a new token."""
        self.async_write_ha_state()

    @property
    def entity_picture(self) -> str | None:
        """Return the game image, with the current token of the Xbox image entity."""
        details = self.coordinator.data.get("current_game_details", {})
        image = details.get("entity_picture")
        if not image:
            return None
        image_entity = self.coordinator.now_playing_image_entity_id()
        state = self.hass.states.get(image_entity) if image_entity else None
        live = state.attributes.get("entity_picture") if state else None
        return str(live or image)

    @property
    def icon(self) -> str | None:
        """Fallback icon if no entity picture is available."""
        if self.entity_picture:
            return None
        return "mdi:microsoft-xbox-controller"

    @property
    def native_value(self) -> str:
        """Return the game name or 'offline_status'."""
        val = self.coordinator.data.get("current_game_name")
        return str(val) if val else "offline_status"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details including Publisher and Walkthrough URL."""
        details = self.coordinator.data.get("current_game_details")
        attrs = {}

        if isinstance(details, dict):
            # Includes platform, achievements, gs, ta_score, hours, completion, urls
            attrs.update(details)

        # Add current publisher from Xbox entity for verification
        game_info = self.coordinator.get_game_info_local()
        if game_info:
            attrs["publisher"] = game_info.get("publisher")

        attrs["last_update"] = self.coordinator.data.get("last_update")
        return attrs
