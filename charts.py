"""Small, clean charts for the result pages (Altair). Colours: blue and orange from the validated categorical palette; one axis, thin rounded bars, the counts in the labels."""
import collections
import altair as alt
import pandas as pd

BLUE, ORANGE = "#257de0", "#f47230"

def _bars(df, color, title, height):
    ch = alt.Chart(df).encode(
        y=alt.Y("label:N", sort=alt.SortField("records", order="descending"), title=None, axis=alt.Axis(labelLimit=330, ticks=False, domain=False)),
        x=alt.X("records:Q", title=None, axis=alt.Axis(format="~s", grid=True, gridOpacity=0.25, domain=False, ticks=False, tickCount=4)),
        color=color, tooltip=[alt.Tooltip("name:N", title="Group"), alt.Tooltip("records:Q", title="Records", format=",")])
    return ch.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=18).properties(height=height, title=alt.TitleParams(title, anchor="start", fontSize=13, fontWeight="normal"))

def pie_chart(kept, removed):
    """A pie chart: kept versus removed, with counts and shares in the legend."""
    tot = max(kept + removed, 1)
    df = pd.DataFrame({"name": ["Candidates", "Skipped"], "records": [kept, removed]})
    df["label"] = [f"{n}  {v:,} ({v / tot:.0%})" for n, v in zip(df["name"], df["records"])]
    ch = alt.Chart(df).encode(theta=alt.Theta("records:Q", stack=True),
        color=alt.Color("label:N", scale=alt.Scale(domain=list(df["label"]), range=[BLUE, ORANGE]), legend=alt.Legend(title=None, orient="bottom", labelLimit=320, direction="vertical", padding=14, rowPadding=6)),
        tooltip=[alt.Tooltip("name:N", title="Group"), alt.Tooltip("records:Q", title="Records", format=",")])
    return ch.mark_arc(innerRadius=0, outerRadius=70, stroke="white", strokeWidth=2).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10}, title=alt.TitleParams("How the records split (pie chart)", anchor="start", fontSize=13, fontWeight="normal", offset=14))

def dot_chart(blue, orange, blue_name, orange_name):
    """Two neat discs of dots, like a clustering picture: blue = the first group, orange = the second. The area of a disc is its share of the records. Nothing about the rules."""
    import math
    n = blue + orange
    if n == 0: return None
    dots = 600
    nb = round(dots * blue / n); nb = min(max(nb, 1 if blue else 0), dots - (1 if orange else 0)); no = dots - nb
    c = 0.0105                                                                  # spacing of the dots: the same in both discs, so the area shows the share
    gold = math.pi * (3 - math.sqrt(5))                                         # golden angle: dots pack evenly in a disc
    cb, co = (0.27, 0.5), (0.76, 0.5)
    pts = [(cb[0] + c * math.sqrt(k) * math.cos(k * gold), cb[1] + c * math.sqrt(k) * math.sin(k * gold), blue_name) for k in range(nb)] + \
          [(co[0] + c * math.sqrt(k) * math.cos(k * gold), co[1] + c * math.sqrt(k) * math.sin(k * gold), orange_name) for k in range(no)]
    df = pd.DataFrame(pts, columns=["x", "y", "group"])
    lab = {blue_name: f"{blue_name}  {blue:,} ({blue / n:.0%})", orange_name: f"{orange_name}  {orange:,} ({orange / n:.0%})"}
    df["label"] = df["group"].map(lab)
    sx, sy = alt.Scale(domain=[0, 1], nice=False), alt.Scale(domain=[0.12, 0.88], nice=False)
    ch = alt.Chart(df).encode(
        x=alt.X("x:Q", axis=None, scale=sx), y=alt.Y("y:Q", axis=None, scale=sy),
        color=alt.Color("label:N", scale=alt.Scale(domain=[lab[blue_name], lab[orange_name]], range=[BLUE, ORANGE]), legend=alt.Legend(title=None, orient="bottom", direction="vertical", labelLimit=320, padding=14, rowPadding=6)),
        tooltip=[alt.Tooltip("label:N", title="Group")])
    return ch.mark_circle(size=34, opacity=0.9).properties(width=330, height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams(f"How the records divide (1 dot = about {max(round(n / dots), 1):,} records)", anchor="start", fontSize=13, fontWeight="normal", offset=14)).configure_view(strokeWidth=0)


def stage_pie(matched, passed, step_name, passed_label):
    """A pie chart for one step: records the step matched against records that go on (or could not be matched)."""
    tot = max(matched + passed, 1)
    names = [f"Matched in {step_name}", passed_label]
    df = pd.DataFrame({"name": names, "records": [matched, passed]})
    df["label"] = [f"{n}  {v:,} ({v / tot:.0%})" for n, v in zip(df["name"], df["records"])]
    ch = alt.Chart(df).encode(theta=alt.Theta("records:Q", stack=True),
        color=alt.Color("label:N", scale=alt.Scale(domain=list(df["label"]), range=[BLUE, ORANGE]), legend=alt.Legend(title=None, orient="bottom", labelLimit=320, direction="vertical", padding=14, rowPadding=6)),
        tooltip=[alt.Tooltip("name:N", title="Group"), alt.Tooltip("records:Q", title="Records", format=",")])
    return ch.mark_arc(innerRadius=0, outerRadius=70, stroke="white", strokeWidth=2).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams(f"What {step_name} did with the records (pie chart)", anchor="start", fontSize=13, fontWeight="normal", offset=14))

def group_size_histogram(group_sizes):
    """Two simple bars: customers found in exactly 2 records, and customers found in 3 or more. The count is written above each bar."""
    if not group_sizes: return None
    two = sum(1 for g in group_sizes if g == 2); more = sum(1 for g in group_sizes if g >= 3)
    df = pd.DataFrame({"label": ["2 records", "3 or more records"], "customers": [two, more]})
    df["text"] = [f"{v:,}" for v in df["customers"]]
    top = max(two, more, 1) * 1.18                                                  # room above the tallest bar for its number
    base = alt.Chart(df).encode(x=alt.X("label:N", sort=list(df["label"]), title=None, axis=alt.Axis(labelAngle=0, ticks=False, domain=False)))
    bars = base.mark_bar(color=BLUE, cornerRadiusTopLeft=3, cornerRadiusTopRight=3, size=90).encode(
        y=alt.Y("customers:Q", title="customers", scale=alt.Scale(domain=[0, top]), axis=alt.Axis(format="~s", grid=True, gridOpacity=0.25, domain=False, ticks=False, tickCount=4)),
        tooltip=[alt.Tooltip("label:N", title="One customer found in"), alt.Tooltip("customers:Q", title="Customers", format=",")])
    text = base.mark_text(dy=-8, fontSize=13, color="#bbb").encode(y=alt.Y("customers:Q"), text="text:N")
    return (bars + text).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams("How many times customers repeat", anchor="start", fontSize=13, fontWeight="normal", offset=14))



def funnel_chart(steps):
    """A funnel of numbers. steps = [(label, records)] from the biggest to the smallest; each bar is centred, so the shape narrows like a funnel."""
    df = pd.DataFrame(steps, columns=["label", "records"])
    top = max(df["records"].max(), 1)
    df["lo"] = -df["records"] / 2; df["hi"] = df["records"] / 2; df["mid"] = 0.0
    df["text"] = [f"{v:,}" for v in df["records"]]
    base = alt.Chart(df).encode(y=alt.Y("label:N", sort=list(df["label"]), title=None, axis=alt.Axis(labelLimit=260, ticks=False, domain=False)))
    scale = alt.Scale(domain=[-top / 2 * 1.05, top / 2 * 1.05])
    bars = base.mark_bar(color=BLUE, size=34, cornerRadius=3).encode(x=alt.X("lo:Q", axis=None, scale=scale), x2="hi:Q",
        tooltip=[alt.Tooltip("label:N", title="Stage"), alt.Tooltip("records:Q", title="Records", format=",")])
    text = base.mark_text(color="white", fontSize=13, fontWeight="bold").encode(x=alt.X("mid:Q", axis=None, scale=scale), text="text:N")
    return (bars + text).properties(height=max(60 * len(df), 200), padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams("How the records moved from Step 1 to Step 4 (funnel)", anchor="start", fontSize=13, fontWeight="normal", offset=14))


STATE_COLORS = {"Active": "#257de0", "Likely Active": "#7fb5ee", "Unknown": "#9aa3b2", "Likely Stale": "#f47230"}

def state_pie(counts):
    """A pie chart of the four active states, with counts and shares in the legend."""
    tot = max(sum(counts.values()), 1)
    df = pd.DataFrame({"name": list(counts), "people": list(counts.values())})
    df["label"] = [f"{n}  {v:,} ({v / tot:.0%})" for n, v in zip(df["name"], df["people"])]
    ch = alt.Chart(df).encode(theta=alt.Theta("people:Q", stack=True),
        color=alt.Color("label:N", scale=alt.Scale(domain=list(df["label"]), range=[STATE_COLORS[n] for n in df["name"]]), legend=alt.Legend(title=None, orient="bottom", direction="vertical", labelLimit=320, padding=14, rowPadding=6)),
        tooltip=[alt.Tooltip("name:N", title="State"), alt.Tooltip("people:Q", title="People", format=",")])
    return ch.mark_arc(outerRadius=105).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams("How the people split (pie chart)", anchor="start", fontSize=13, fontWeight="normal", offset=14))

def state_bars(counts):
    """Four upright bars, one per state, the count written above each."""
    df = pd.DataFrame({"state": list(counts), "people": list(counts.values())}); df["text"] = [f"{v:,}" for v in df["people"]]
    top = max(df["people"].max(), 1) * 1.18
    base = alt.Chart(df).encode(x=alt.X("state:N", sort=list(counts), title=None, axis=alt.Axis(labelAngle=0, labelLimit=110, ticks=False, domain=False)))
    bars = base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3, size=55).encode(
        y=alt.Y("people:Q", title="people", scale=alt.Scale(domain=[0, top]), axis=alt.Axis(format="~s", grid=True, gridOpacity=0.25, domain=False, ticks=False, tickCount=4)),
        color=alt.Color("state:N", scale=alt.Scale(domain=list(STATE_COLORS), range=list(STATE_COLORS.values())), legend=None),
        tooltip=[alt.Tooltip("state:N", title="State"), alt.Tooltip("people:Q", title="People", format=",")])
    text = base.mark_text(dy=-8, fontSize=13, color="#bbb").encode(y=alt.Y("people:Q"), text="text:N")
    return (bars + text).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams("People in each state (histogram)", anchor="start", fontSize=13, fontWeight="normal", offset=14))
