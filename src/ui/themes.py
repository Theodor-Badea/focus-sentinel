from textual.theme import Theme

SENTINEL_DARK = Theme(
    name="sentinel-dark",
    primary="#2dd4bf",
    secondary="#38bdf8",
    accent="#fbbf24",
    warning="#fbbf24",
    error="#fb7185",
    success="#34d399",
    foreground="#e6edf3",
    background="#0f1419",
    surface="#161e27",
    panel="#1d2733",
    dark=True,
    variables={
        "border": "#2d3b4d",
        "border-blurred": "#243040",
        "footer-background": "#161e27",
        "footer-key-foreground": "#2dd4bf",
        "input-selection-background": "#2dd4bf 30%",
    },
)

SENTINEL_LIGHT = Theme(
    name="sentinel-light",
    primary="#0f766e",
    secondary="#0284c7",
    accent="#d97706",
    warning="#d97706",
    error="#dc2626",
    success="#059669",
    foreground="#0f172a",
    background="#f4f6f9",
    surface="#ffffff",
    panel="#e8edf3",
    dark=False,
    variables={
        "border": "#cbd5e1",
        "border-blurred": "#dbe3ec",
        "footer-background": "#e8edf3",
        "footer-key-foreground": "#0f766e",
        "input-selection-background": "#0f766e 25%",
    },
)
