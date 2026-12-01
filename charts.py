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

def histogram_chart(res, n):
    """A histogram of all records by how many rules could match them. Zero (orange) = removed, one or more (blue) = kept: the bars show the difference."""
    cnt = collections.Counter(min(len(res[i]), 3) for i in range(n))
    df = pd.DataFrame({"rules": [0, 1, 2, 3], "records": [cnt.get(k, 0) for k in range(4)]})
    df["rules_label"] = ["0 (skipped)", "1", "2", "3 or more"]
    df["group"] = ["Skipped", "Candidates", "Candidates", "Candidates"]
    ch = alt.Chart(df).encode(
        x=alt.X("rules_label:N", sort=list(df["rules_label"]), title="rules that could match the record", axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
        y=alt.Y("records:Q", title="records", axis=alt.Axis(format="~s", grid=True, gridOpacity=0.25, domain=False, ticks=False, tickCount=4)),
        color=alt.Color("group:N", scale=alt.Scale(domain=["Candidates", "Skipped"], range=[BLUE, ORANGE]), legend=alt.Legend(title=None, orient="bottom")),
        tooltip=[alt.Tooltip("rules_label:N", title="Rules that match"), alt.Tooltip("records:Q", title="Records", format=","), alt.Tooltip("group:N", title="Group")])
    return ch.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10}, title=alt.TitleParams("How many rules match each record (histogram)", anchor="start", fontSize=13, fontWeight="normal", offset=14))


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
    """A histogram of the groups a step formed: how many groups have 2, 3, 4 ... records."""
    if not group_sizes: return None
    cnt = collections.Counter(min(s, 6) for s in group_sizes)
    df = pd.DataFrame({"size": list(range(2, 7)), "groups": [cnt.get(k, 0) for k in range(2, 7)]})
    df["label"] = ["2", "3", "4", "5", "6 or more"]
    ch = alt.Chart(df).encode(
        x=alt.X("label:N", sort=list(df["label"]), title="records in the group", axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
        y=alt.Y("groups:Q", title="groups", axis=alt.Axis(format="~s", grid=True, gridOpacity=0.25, domain=False, ticks=False, tickCount=4)),
        tooltip=[alt.Tooltip("label:N", title="Records in the group"), alt.Tooltip("groups:Q", title="Groups", format=",")])
    return ch.mark_bar(color=BLUE, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).properties(height=330, padding={"top": 14, "bottom": 10, "left": 10, "right": 10},
        title=alt.TitleParams("How big the groups are (histogram)", anchor="start", fontSize=13, fontWeight="normal", offset=14))

