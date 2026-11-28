"""
Plotly figures for the app. Pure functions: data in, figure out.

Colour-blind-friendly palette (validated with a CVD checker):
  blue   = recommended pumping (follows crop need)
  aqua   = planned pumping / saved water
  orange = possible shortage (always paired with a ⚠ label, never colour alone)
  black  = baseline (today's norm), grey = net crop need / gravity sections
"""

import pandas as pd
import plotly.graph_objects as go

INK = "#0b0b0b"
GREY = "#898781"
DARK_GREY = "#52514e"
BLUE = "#2a78d6"
AQUA = "#1baf7a"
ORANGE = "#eb6834"
AQUA_FILL = "rgba(27, 175, 122, 0.28)"
ORANGE_FILL = "rgba(235, 104, 52, 0.22)"
GRID = "#e1e0d9"

# Settings for Plotly's built-in camera button ("Download plot as PNG")
PNG_CONFIG = {
    "displaylogo": False,
    "toImageButtonOptions": {"format": "png", "scale": 2},
}


def _base_layout(fig: go.Figure, title: str, y_title: str, height: int = 460) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=16)),
        height=height,
        margin=dict(l=10, r=10, t=80, b=10),
        plot_bgcolor="#fcfcfb",
        paper_bgcolor="#ffffff",
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="white"),
    )
    fig.update_yaxes(title=y_title, gridcolor=GRID, zeroline=True, zerolinecolor="#c3c2b7")
    fig.update_xaxes(gridcolor=GRID, showgrid=False, linecolor="#c3c2b7")
    return fig


def plan_chart(daily: pd.DataFrame) -> go.Figure:
    """Season line chart: baseline vs recommended vs planned, plus net crop need."""
    d = daily.copy()
    k = 1000.0  # plot in thousand m3/day so the axis stays readable
    x = d["date"]
    base = d["baseline_m3"] / k
    planned = d["planned_m3"] / k
    rec = d["recommended_m3"] / k
    # Shortage band: from baseline up to recommended, only on shortage days
    short_top = base.where(~d["shortage"], rec)

    fig = go.Figure()
    # --- shaded bands (drawn first, no hover) ---
    fig.add_trace(go.Scatter(x=x, y=base, mode="lines", line=dict(width=0),
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=planned, mode="lines", line=dict(width=0),
                             fill="tonexty", fillcolor=AQUA_FILL,
                             name="Saved water (baseline − planned)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=base, mode="lines", line=dict(width=0),
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=short_top, mode="lines", line=dict(width=0),
                             fill="tonexty", fillcolor=ORANGE_FILL,
                             name="⚠ Possible shortage (need above norm)", hoverinfo="skip"))
    # --- lines ---
    fmt = "%{y:,.1f} thousand m³"
    fig.add_trace(go.Scatter(x=x, y=d["net_need_m3"] / k, name="Net crop need (at the root zone)",
                             line=dict(color=GREY, width=2, dash="dot"), hovertemplate=fmt))
    fig.add_trace(go.Scatter(x=x, y=rec, name="Recommended pumping (need ÷ efficiencies)",
                             line=dict(color=BLUE, width=2, dash="dash"), hovertemplate=fmt))
    fig.add_trace(go.Scatter(x=x, y=base, name="Baseline: today's norm",
                             line=dict(color=INK, width=2), hovertemplate=fmt))
    fig.add_trace(go.Scatter(x=x, y=planned, name="Planned pumping (PumpBrain)",
                             line=dict(color=AQUA, width=3), hovertemplate=fmt))

    _base_layout(fig, "Daily pumping over the season", "Water volume (thousand m³ per day)", 560)
    # Legend below the plot so it never collides with the title
    fig.update_layout(hovermode="x unified", margin=dict(b=10),
                      legend=dict(orientation="h", yanchor="top", y=-0.08, x=0))
    fig.update_xaxes(hoverformat="%d %b %Y")
    return fig


def water_balance_chart(totals: dict) -> go.Figure:
    """Season water balance: pumped and delivered, today vs PumpBrain, against crop need."""
    m = 1e6  # million m3
    cats = ["Pumped from the source", "Delivered to fields (after canal losses)"]
    today = [totals["baseline_m3"] / m, totals["baseline_delivered_m3"] / m]
    plan = [totals["planned_m3"] / m, totals["planned_delivered_m3"] / m]

    fig = go.Figure()
    fig.add_trace(go.Bar(x=cats, y=today, name="Today (norm)", marker_color=DARK_GREY,
                         text=[f"{v:,.1f}" for v in today], textposition="outside",
                         hovertemplate="%{y:,.2f} million m³<extra>Today</extra>"))
    fig.add_trace(go.Bar(x=cats, y=plan, name="With PumpBrain", marker_color=AQUA,
                         text=[f"{v:,.1f}" for v in plan], textposition="outside",
                         hovertemplate="%{y:,.2f} million m³<extra>PumpBrain</extra>"))
    need = totals["net_need_m3"] / m
    fig.add_hline(y=need, line=dict(color=BLUE, width=2, dash="dash"),
                  annotation_text=f"Crop net need: {need:,.1f} million m³",
                  annotation_position="top right", annotation_font_color=INK)
    _base_layout(fig, "Season water balance", "Water volume (million m³ per season)", 420)
    top = max(today + plan + [need])
    fig.update_yaxes(range=[0, top * 1.2])
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08)
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    return fig


def ranking_chart(ranked: pd.DataFrame, value_col: str, title: str, x_title: str,
                  value_fmt: str = ",.2f") -> go.Figure:
    """Horizontal bars, best section on top. Colour = after pump (blue) or gravity (grey)."""
    d = ranked.iloc[::-1]  # plotly draws bottom-up
    colors = [BLUE if after else GREY for after in d["is_after_pump"]]
    labels = [f"{r}. {n}" for r, n in zip(d["rank"], d["name"])]
    fig = go.Figure(go.Bar(
        x=d[value_col], y=labels, orientation="h", marker_color=colors,
        text=[format(v, value_fmt) for v in d[value_col]], textposition="outside",
        hovertemplate="%{y}<br>%{x:" + value_fmt + "}<extra></extra>",
    ))
    # Legend entries for the two colours
    fig.add_trace(go.Bar(x=[None], y=[None], marker_color=BLUE, name="After a pump", orientation="h"))
    fig.add_trace(go.Bar(x=[None], y=[None], marker_color=GREY, name="Gravity (no pumping energy)",
                         orientation="h"))
    fig.data[0].showlegend = False
    _base_layout(fig, title, "", height=90 + 46 * len(d))
    fig.update_xaxes(title=x_title, showgrid=True, gridcolor=GRID,
                     range=[0, max(d[value_col].max(), 1e-9) * 1.25])
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)")
    fig.update_layout(bargap=0.35, legend=dict(y=1.0))
    return fig
