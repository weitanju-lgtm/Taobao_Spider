import plotly.express as px
import plotly.graph_objects as go

COLORS = ["#FF5000", "#FF7A33", "#FF9A66", "#FFBA99", "#FFDACC"]

FONT_FAMILY = "Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif"
LAYOUT_BASE = dict(
    margin=dict(t=44, b=10, l=10, r=10),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=FONT_FAMILY, color="#333333"),
)


def _layout(fig, title="", **extra):
    fig.update_layout(
        title=dict(text=title, font=dict(family=FONT_FAMILY, size=15, color="#1a1a1a")),
        title_x=0.5,
        **LAYOUT_BASE, **extra,
    )
    return fig


def pie_chart(labels, values, title="", hole=0.4):
    fig = go.Figure(data=[go.Pie(
        labels=labels, values=values, hole=hole,
        marker=dict(colors=COLORS, line=dict(color="white", width=2)),
        textinfo="label+percent",
        textfont=dict(family=FONT_FAMILY),
    )])
    return _layout(fig, title)


def histogram(data, x, title="", nbins=20):
    fig = px.histogram(
        data, x=x, nbins=nbins, title=title,
        color_discrete_sequence=[COLORS[0]],
    )
    fig.update_traces(marker=dict(line=dict(color="white", width=1)))
    return _layout(fig, title)


def box_plot(data, x, y, title="", color=None):
    if color is None:
        color = x
    fig = px.box(data, x=x, y=y, color=color, title=title,
                 color_discrete_sequence=COLORS)
    return _layout(fig, title)


def scatter_plot(data, x, y, color=None, size=None, hover_data=None, title=""):
    fig = px.scatter(
        data, x=x, y=y, color=color, size=size, hover_data=hover_data,
        title=title, color_discrete_sequence=COLORS,
    )
    return _layout(fig, title)
