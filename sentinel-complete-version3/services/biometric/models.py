from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime


# ── Événements envoyés par le frontend ───────────────────────────────────────

class KeystrokeEvent(BaseModel):
    """Frappe clavier : temps entre press et release d'une touche."""
    type: Literal["keystroke"] = "keystroke"
    key: str
    dwell_ms: float = Field(ge=0, description="Durée d'appui en ms")
    flight_ms: Optional[float] = Field(None, description="Délai depuis la touche précédente")
    timestamp_ms: float


class MouseMoveEvent(BaseModel):
    """Mouvement souris : vitesse et direction."""
    type: Literal["mouse_move"] = "mouse_move"
    x: float
    y: float
    speed_px_ms: float = Field(ge=0)
    angle_deg: Optional[float] = None
    timestamp_ms: float


class MouseClickEvent(BaseModel):
    """Clic souris : position et délai."""
    type: Literal["mouse_click"] = "mouse_click"
    x: float
    y: float
    button: str = "left"
    time_since_last_click_ms: Optional[float] = None
    timestamp_ms: float


class ScrollEvent(BaseModel):
    """Scroll : vitesse et direction."""
    type: Literal["scroll"] = "scroll"
    delta_y: float
    speed: float = Field(ge=0)
    timestamp_ms: float


class BiometricBatch(BaseModel):
    """Batch d'événements envoyé par le frontend via WebSocket."""
    session_id: str
    user_id: Optional[str] = None
    transaction_id: Optional[str] = None
    keystrokes: list[KeystrokeEvent] = []
    mouse_moves: list[MouseMoveEvent] = []
    mouse_clicks: list[MouseClickEvent] = []
    scrolls: list[ScrollEvent] = []
    collected_at: datetime


# ── Réponses ──────────────────────────────────────────────────────────────────

class BiometricScore(BaseModel):
    session_id: str
    bot_score: float = Field(ge=0.0, le=1.0, description="0=humain, 1=bot")
    is_bot_suspected: bool
    confidence: float = Field(ge=0.0, le=1.0)
    signals: dict = Field(default_factory=dict, description="Détail des signaux détectés")
    events_analyzed: int
    scored_at: datetime


class SessionStats(BaseModel):
    session_id: str
    total_events: int
    keystroke_count: int
    mouse_move_count: int
    mouse_click_count: int
    scroll_count: int
    bot_score: float
    is_bot_suspected: bool
    last_update: datetime
