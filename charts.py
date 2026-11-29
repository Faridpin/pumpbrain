"""
Plotly figures for the app. Pure functions: data in, figure out.

One colour meaning everywhere (checked for colour-blind readability):
  grey  = baseline (today's pumping)
  blue  = PumpBrain plan (the app's accent colour); light blue fill = savings
  green = crop need
  amber = possible shortage (always with a ⚠ label, never colour alone)

Chart titles are shown by the app above each chart (so they never collide with
the legend); figures keep the legend at the top.
"""

import pandas as pd
import plotly.graph_objects as go

# --- colours -----------------------------------------------------------------
TEXT = "#2b2f36"
MUTED = "#6b7280"
GRID = "#eceef1"
AXIS = "#d5d9de"
GREY = "#6b6f76"        # baseline / gravity sections
BLUE = "#2a78d6"        # PumpBrain plan / after-pump sections
GREEN = "#15a06e"       # crop need
AMBER = "#e8a317"       # warnings only
BLUE_FILL = "rgba(42, 120, 214, 0.16)"
AMBER_FILL = "rgba(232, 163, 23, 0.28)"
FONT = '"Source Sans Pro", "Source Sans 3", system-ui, -apple-system, "Segoe UI", sans-serif'

# Plotly's built-in camera button ("Download plot as PNG"), at 2x resolution
PNG_CONFIG = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],
    "toImageButtonOptions": {"format": "png", "scale": 2},
}


def style(fig: go.Figure, y_title: str = "", x_title: str = "", height: int = 420) -> go.Figure:
    """The one shared chart style: same font, light grid, no borders, legend on top."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        font=dict(family=FONT, size=13, color=TEXT),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, xanchor="left",
                    bgcolor="rgba(0,0,0,0)", font=dict(size=12)),
        hoverlabel=dict(bgcolor="#ffffff", bordercolor=AXIS, font=dict(family=FONT, color=TEXT)),
        separators=".,",  # 1,234.5
    )
    fig.update_xaxes(title=x_title, showgrid=False, showline=True, linecolor=AXIS,
                     ticks="outside", tickcolor=AXIS, title_font=dict(size=12, color=MUTED))
    fig.update_yaxes(title=y_title, gridcolor=GRID, zeroline=True, zerolinecolor=AXIS,
                     showline=False, tickformat=",", title_font=dict(size=12, color=MUTED))
    return fig


def plan_chart(daily: pd.DataFrame) -> go.Figure:
    """Season chart: baseline vs PumpBrain plan, with crop need, savings and shortages."""
    d = daily
    k = 1000.0  # axis in thousand m3/day; hover shows exact m3
    x = d["date"]
    base, planned, rec = d["baseline_m3"], d["planned_m3"], d["recommended_m3"]
    short_top = base.where(~d["shortage"], rec)  # shortage band: baseline -> need

    fig = go.Figure()

    def band(lower, upper, fill, name):
        fig.add_trace(go.Scatter(x=x, y=lower / k, mode="lines", line=dict(width=0),
                                 showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=x, y=upper / k, mode="lines", line=dict(width=0),
                                 fill="tonexty", fillcolor=fill, name=name, hoverinfo="skip"))

    def line(values, name, color, width, dash="solid"):
        fig.add_trace(go.Scatter(x=x, y=values / k, customdata=values, name=name,
                                 line=dict(color=color, width=width, dash=dash),
                                 hovertemplate="%{customdata:,.0f} m³"))

    band(base, planned, BLUE_FILL, "Saved water")
    band(base, short_top, AMBER_FILL, "⚠ Possible shortage")
    line(d["net_need_m3"], "Net crop need (root zone)", GREEN, 1.5, "dot")
    line(rec, "Crop need at the pump (incl. losses)", GREEN, 2, "dash")
    line(base, "Baseline: today's pumping", GREY, 2)
    line(planned, "PumpBrain plan", BLUE, 3)

    style(fig, "Water pumped (thousand m³/day)", height=500)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(hoverformat="%d %b %Y", tickformat="%b")
    return fig


def water_balance_chart(totals: dict) -> go.Figure:
    """Season totals: pumped and delivered, today vs PumpBrain, against crop need."""
    m = 1e6  # million m3
    cats = ["Pumped from the source", "Delivered to fields"]
    today = [totals["baseline_m3"] / m, totals["baseline_delivered_m3"] / m]
    plan = [totals["planned_m3"] / m, totals["planned_delivered_m3"] / m]

    fig = go.Figure()
    for name, values, color in [("Today (baseline)", today, GREY), ("PumpBrain plan", plan, BLUE)]:
        fig.add_trace(go.Bar(
            x=cats, y=values, name=name, marker=dict(color=color, line_width=0),
            text=[f"{v:,.1f}" for v in values], textposition="outside",
            textfont=dict(color=TEXT), cliponaxis=False,
            hovertemplate="%{x}: %{y:,.1f} million m³<extra>" + name + "</extra>"))
    need = totals["net_need_m3"] / m
    # Dashed line across the whole chart for crop need, shown in the legend
    fig.add_hline(y=need, line=dict(color=GREEN, width=2, dash="dash"),
                  showlegend=True, name=f"Net crop need ({need:,.1f})")

    style(fig, "Season volume (million m³)", height=400)
    fig.update_yaxes(range=[0, max(today + plan + [need]) * 1.18])
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08)
    return fig


def ranking_chart(ranked: pd.DataFrame, value_col: str, x_title: str,
                  value_fmt: str = ",.2f") -> go.Figure:
    """Horizontal bars, best section on top. Blue = after a pump, grey = gravity."""
    d = ranked.iloc[::-1]  # Plotly draws bottom-up
    labels = [f"{r}. {n}" for r, n in zip(d["rank"], d["name"])]
    fig = go.Figure()
    for after, name, color in [(True, "After a pump", BLUE), (False, "Gravity (no pumping energy)", GREY)]:
        part = d["is_after_pump"] == after
        fig.add_trace(go.Bar(
            x=d[value_col].where(part), y=labels, orientation="h", name=name,
            marker=dict(color=color, line_width=0),
            text=[format(v, value_fmt) if p else "" for v, p in zip(d[value_col], part)],
            textposition="outside", textfont=dict(color=TEXT), cliponaxis=False,
            hovertemplate="%{y}<br>%{x:" + value_fmt + "}<extra></extra>"))
    style(fig, x_title="", height=110 + 44 * len(d))
    # Extra room on the right so value labels are never cut off on narrow screens
    fig.update_layout(margin=dict(r=24))
    top = d[value_col].max()
    x_max = top * 1.45 if pd.notna(top) and top > 0 else 1.0  # all zero: keep a sane 0–1 axis
    fig.update_xaxes(title=x_title, showgrid=True, gridcolor=GRID, tickformat=",", nticks=5,
                     range=[0, x_max])
    fig.update_yaxes(showgrid=False, zeroline=False, tickformat="")
    fig.update_layout(barmode="overlay", bargap=0.35)
    return fig
