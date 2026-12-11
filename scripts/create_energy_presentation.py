from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".matplotlib-cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from energy.energy_calculator import EnergyAssumptions, compute_lap_energy_profile

OUT = ROOT / "LatentLap_Energy_Estimation_Visual.pptx"
ASSETS = ROOT / "data" / "energy" / "presentation_assets"
ASSETS.mkdir(parents=True, exist_ok=True)
NAVY, PANEL, PANEL2 = "080B10", "111923", "172330"
WHITE, MUTED, RED, BLUE, GREEN, GOLD = "F4F7FB", "A7B2C0", "E10600", "65BAFF", "74D6A4", "F3C969"


def rgb(value):
    return RGBColor.from_string(value)


def load_example():
    data = json.loads((ROOT / "store/telemetry/2026_Australia_Q.json").read_text(encoding="utf-8"))
    n = len(data["speed"])
    df = pd.DataFrame({
        "Speed": data["speed"], "Brake": data["brake"], "Throttle": data["throttle"],
        "Distance": np.arange(n) * float(data["resolution_m"]),
    })
    return data, df, compute_lap_energy_profile(df, EnergyAssumptions())


def render_dashboard_charts(df, profile):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    bg, fg, grid = "#" + PANEL, "#" + WHITE, "#33404D"
    fig, ax = plt.subplots(figsize=(7.8, 4.5), dpi=180)
    fig.patch.set_facecolor(bg); ax.set_facecolor(bg)
    ax.plot(df.Distance, df.Speed, color="#" + BLUE, lw=2.3)
    for i, ev in enumerate(profile["events"]):
        ax.axvspan(ev.d_start_m, ev.d_end_m, color="#" + RED, alpha=.2)
        if i < 8:
            ax.text((ev.d_start_m + ev.d_end_m) / 2, ax.get_ylim()[1] * .91, f"B{i+1}", color="#FF827B", ha="center", fontsize=8)
    ax.set_title("RUS · Speed vs Distance (with Braking Zones)", color=fg, loc="left", pad=12, fontsize=13, weight="bold")
    ax.set_xlabel("Distance (m)", color="#" + MUTED); ax.set_ylabel("Speed (kph)", color="#" + MUTED)
    ax.tick_params(colors="#" + MUTED); ax.grid(color=grid, alpha=.5, lw=.6)
    for spine in ax.spines.values(): spine.set_color(grid)
    fig.tight_layout(pad=1.2); fig.savefig(ASSETS / "speed_braking.png", facecolor=bg); plt.close(fig)

    seg = profile["segments"]
    active = seg[seg.braking_ke_loss_kj > 0].copy()
    fig, ax = plt.subplots(figsize=(7.8, 4.5), dpi=180)
    fig.patch.set_facecolor(bg); ax.set_facecolor(bg)
    x = np.arange(len(active)); bw = .38
    ax.bar(x-bw/2, active.braking_ke_loss_kj, width=bw, color="#" + BLUE, label="Braking KE loss · physics estimate")
    ax.bar(x+bw/2, active.estimated_recoverable_energy_kj, width=bw, color="#" + RED, label="Recoverable energy · proxy")
    ax.set_xticks(x, [f"Seg {int(i)}" for i in active.segment_index]); ax.set_ylabel("Energy (kJ)", color="#" + MUTED)
    ax.set_title("Estimated Energy by Track Segment", color=fg, loc="left", pad=12, fontsize=13, weight="bold")
    ax.tick_params(colors="#" + MUTED); ax.grid(axis="y", color=grid, alpha=.5, lw=.6)
    for spine in ax.spines.values(): spine.set_color(grid)
    ax.legend(frameon=False, labelcolor="#" + MUTED, ncol=2, loc="upper right", fontsize=8)
    fig.tight_layout(pad=1.2); fig.savefig(ASSETS / "segment_energy.png", facecolor=bg); plt.close(fig)

    fig, axs = plt.subplots(2, 1, figsize=(7.8, 4.5), dpi=180, sharex=True)
    fig.patch.set_facecolor(bg)
    for ax in axs: ax.set_facecolor(bg)
    axs[0].plot(df.Distance, df.Throttle, color="#" + GREEN, lw=1.8); axs[0].fill_between(df.Distance, df.Throttle, color="#" + GREEN, alpha=.12)
    axs[0].set_ylabel("Throttle (%)", color="#" + MUTED); axs[0].set_ylim(-3, 105)
    axs[1].plot(df.Distance, df.Brake, color="#" + RED, lw=1.8); axs[1].fill_between(df.Distance, df.Brake, color="#" + RED, alpha=.2)
    axs[1].set_ylabel("Brake (0–1)", color="#" + MUTED); axs[1].set_xlabel("Distance (m)", color="#" + MUTED); axs[1].set_ylim(-.05, 1.05)
    for ax in axs:
        ax.tick_params(colors="#" + MUTED); ax.grid(color=grid, alpha=.5, lw=.6)
        for spine in ax.spines.values(): spine.set_color(grid)
    axs[0].set_title("Observed Driver Inputs", color=fg, loc="left", pad=8, fontsize=13, weight="bold")
    fig.tight_layout(pad=1.2); fig.savefig(ASSETS / "inputs.png", facecolor=bg); plt.close(fig)


def render_concept_visuals(df, profile):
    bg, panel, fg, muted, grid = "#" + NAVY, "#" + PANEL, "#" + WHITE, "#" + MUTED, "#33404D"

    def canvas(title):
        fig, ax = plt.subplots(figsize=(7.8, 4.5), dpi=180)
        fig.patch.set_facecolor(bg); ax.set_facecolor(bg); ax.axis("off")
        ax.text(.03,.94,title,transform=ax.transAxes,color=fg,fontsize=15,fontweight="bold",va="top")
        return fig, ax

    def box(ax, xy, wh, title, body, accent=BLUE):
        x,y=xy; w,h=wh
        patch=plt.Rectangle((x,y),w,h,transform=ax.transAxes,facecolor=panel,edgecolor="#263746",lw=1.2,joinstyle="round")
        accent_color = accent if accent.startswith("#") else "#" + accent
        ax.add_patch(patch); ax.add_patch(plt.Rectangle((x,y),.018,h,transform=ax.transAxes,color=accent_color,lw=0))
        ax.text(x+.055,y+h-.055,title,transform=ax.transAxes,color=accent_color,fontsize=10,fontweight="bold",va="top")
        if body:
            ax.text(x+.055,y+h-.115,body,transform=ax.transAxes,color=fg,fontsize=9.2,va="top",linespacing=1.25)

    fig,ax=canvas("What public telemetry tells us")
    box(ax,(.04,.53),(.42,.29),"AVAILABLE","Speed · Brake · Throttle\nGear · RPM · Distance",GREEN)
    box(ax,(.54,.53),(.42,.29),"NOT PUBLISHED","Battery state of charge\nExact electrical recovery\nTeam deployment map",RED)
    ax.annotate("bounded estimate",xy=(.75,.35),xytext=(.25,.35),xycoords="axes fraction",textcoords="axes fraction",color="#"+BLUE,fontsize=12,fontweight="bold",ha="center",arrowprops=dict(arrowstyle="->",color="#"+BLUE,lw=2))
    ax.text(.5,.15,"Observed behaviour is the input; energy values remain estimates.",transform=ax.transAxes,color=muted,fontsize=10,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"problem.png",facecolor=bg); plt.close(fig)

    fig,ax=canvas("Keep each evidence type distinct")
    labels=[("01  /  OBSERVED","Public telemetry channels",BLUE),("02  /  ASSUMED","Mass, efficiency, power cap",GOLD),("03  /  PHYSICS","Braking-energy proxy",RED),("04  /  ML","Prediction of the proxy",GREEN)]
    for i,(title,body,col) in enumerate(labels):
        y=.70-i*.18
        ax.add_patch(plt.Rectangle((.08,y),.82,.14,transform=ax.transAxes,facecolor=panel,edgecolor="#263746",lw=1))
        ax.add_patch(plt.Rectangle((.08,y),.018,.14,transform=ax.transAxes,color="#"+col,lw=0))
        ax.text(.13,y+.09,title,transform=ax.transAxes,color="#"+col,fontsize=10,fontweight="bold",va="center")
        ax.text(.48,y+.09,body,transform=ax.transAxes,color=fg,fontsize=9,va="center")
    fig.tight_layout(); fig.savefig(ASSETS/"evidence.png",facecolor=bg); plt.close(fig)

    fig,ax=canvas("The processing path")
    steps=[("TELEMETRY","sampled lap"),("EVENTS","brake zones"),("PHYSICS","bounded proxy"),("SEGMENTS","lap summary"),("ML","optional estimate")]
    for i,(a,b) in enumerate(steps):
        x=.035+i*.193
        box(ax,(x,.49),(.17,.27),a,b,[BLUE,RED,GOLD,GREEN,BLUE][i])
        if i<4: ax.annotate("",xy=(x+.19,.62),xytext=(x+.17,.62),xycoords="axes fraction",arrowprops=dict(arrowstyle="->",color=muted,lw=1.5))
    ax.text(.5,.28,"Each stage has a named input and an inspectable output.",transform=ax.transAxes,color=muted,fontsize=10,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"workflow.png",facecolor=bg); plt.close(fig)

    fig,ax=canvas("From speed change to an energy proxy")
    box(ax,(.05,.59),(.33,.23),"OBSERVED","v_before\nv_after",BLUE)
    box(ax,(.56,.59),(.37,.23),"ASSUMED","vehicle mass m",GOLD)
    ax.text(.5,.44,"ΔKE = ½ m (v_before² − v_after²)",transform=ax.transAxes,color=fg,fontsize=14,fontweight="bold",ha="center")
    box(ax,(.05,.12),(.39,.22),"EFFICIENCY","η × ΔKE",GREEN)
    box(ax,(.56,.12),(.37,.22),"POWER LIMIT","MGU-K cap × time",RED)
    ax.annotate("",xy=(.5,.37),xytext=(.5,.41),xycoords="axes fraction",arrowprops=dict(arrowstyle="->",color="#"+BLUE,lw=2))
    ax.text(.5,.06,"Event proxy = the smaller constrained recovery estimate",transform=ax.transAxes,color=muted,fontsize=9,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"formula.png",facecolor=bg); plt.close(fig)

    fig,ax=canvas("Two models learn the same defined target")
    box(ax,(.035,.51),(.32,.28),"FEATURES","Kinematics\nDriver inputs\nTrack + weather",BLUE)
    box(ax,(.43,.64),(.25,.2),"RANDOM FOREST","many trees",GREEN)
    box(ax,(.43,.36),(.25,.2),"XGBOOST","boosted trees",RED)
    box(ax,(.75,.49),(.22,.3),"OUTPUT","Recoverable\nenergy proxy\n(kJ)",GOLD)
    for y in [.74,.46]: ax.annotate("",xy=(.42,y),xytext=(.36,y),xycoords="axes fraction",arrowprops=dict(arrowstyle="->",color=muted,lw=1.5))
    for y in [.74,.46]: ax.annotate("",xy=(.74,.64),xytext=(.69,y),xycoords="axes fraction",arrowprops=dict(arrowstyle="->",color=muted,lw=1.5))
    ax.text(.5,.16,"Target fields that reveal braking energy are excluded from features.",transform=ax.transAxes,color=muted,fontsize=9,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"models.png",facecolor=bg); plt.close(fig)

    s=profile["summary"]
    fig,ax=canvas("A real extract · a modelled estimate")
    metrics=[("7.67 MJ", "Braking KE loss", BLUE),(f"{s['estimated_recoverable_energy_kj']/1000:.2f} MJ","Recoverable proxy",RED),(str(s["braking_event_count"]),"Detected events",GREEN),(f"{s['energy_recovery_potential_pct']:.1f}%","Potential ratio",GOLD)]
    for i,(v,l,c) in enumerate(metrics):
        x=.045+(i%2)*.48; y=.52-(i//2)*.29
        box(ax,(x,y),(.43,.235),l,"",c)
        ax.text(x+.055,y+.035,v,transform=ax.transAxes,color=fg,fontsize=17,fontweight="bold",va="bottom")
    ax.text(.5,.07,"2026 Australian GP · Qualifying · RUS · default assumptions",transform=ax.transAxes,color=muted,fontsize=9,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"results.png",facecolor=bg); plt.close(fig)

    # Show the same lap under a small range of explicit recovery-efficiency assumptions.
    from energy.energy_calculator import EnergyAssumptions
    fig,ax=canvas("Assumptions change the recoverable proxy")
    efficiencies=[.4,.55,.65,.8]
    values=[]
    for efficiency in efficiencies:
        res=compute_lap_energy_profile(df,EnergyAssumptions(car_mass_kg=805,recovery_efficiency=efficiency,mguk_max_harvest_kw=350))["summary"]
        values.append(res["estimated_recoverable_energy_kj"])
    bars=ax.bar([f"{v:.0%}" for v in efficiencies],values,color=["#"+BLUE,"#"+BLUE,"#"+RED,"#"+GREEN],width=.62)
    ax.set_facecolor(bg); ax.axis("on"); ax.set_position([.12,.16,.8,.53])
    ax.set_title("Assumed recovery efficiency",color=fg,loc="left",fontsize=11,pad=6)
    ax.set_ylabel("Recoverable proxy (kJ)",color=muted); ax.tick_params(colors=muted); ax.grid(axis="y",color=grid,alpha=.5)
    for spine in ax.spines.values(): spine.set_color(grid)
    for b,v in zip(bars,values): ax.text(b.get_x()+b.get_width()/2,b.get_height()+30,f"{v:,.0f}",ha="center",color=fg,fontsize=9)
    ax.text(.03,-.2,"Same lap · 805 kg mass · 350 kW cap",transform=ax.transAxes,color=muted,fontsize=9)
    fig.tight_layout(); fig.savefig(ASSETS/"assumptions.png",facecolor=bg); plt.close(fig)

    fig,ax=canvas("One lap, several braking events")
    t=np.linspace(0,2*np.pi,500)
    x=.5+.35*np.cos(t)+.035*np.sin(3*t); y=.48+.34*np.sin(t)+.04*np.cos(2*t)
    ax.plot(x,y,color="#"+BLUE,lw=3,transform=ax.transAxes)
    events=profile["events"]
    for i,ev in enumerate(events):
        pos=min(.99,(ev.d_start_m+ev.d_end_m)/max(profile["summary"]["lap_distance_m"],1))
        k=int(pos*(len(t)-1)); ax.scatter([x[k]],[y[k]],s=85,color="#"+RED,edgecolors="#"+WHITE,linewidths=.8,transform=ax.transAxes,zorder=4)
        ax.text(x[k]+.02,y[k]+.025,f"B{i+1}",transform=ax.transAxes,color=fg,fontsize=9,fontweight="bold")
    ax.text(.5,.06,"Schematic lap view · marker positions follow distance, not circuit GPS",transform=ax.transAxes,color=muted,fontsize=8.5,ha="center")
    fig.tight_layout(); fig.savefig(ASSETS/"takeaways.png",facecolor=bg); plt.close(fig)


def add_text(slide, x, y, w, h, text, size, color=WHITE, bold=False, font="Aptos", align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame; tf.clear(); tf.word_wrap = True
    tf.margin_left = Inches(.02); tf.margin_right = Inches(.02)
    tf.margin_top = Inches(.01); tf.margin_bottom = Inches(.01)
    p = tf.paragraphs[0]; p.alignment = align
    run = p.add_run(); run.text = text
    run.font.name = font; run.font.size = Pt(size); run.font.bold = bold; run.font.color.rgb = rgb(color)
    return box


def add_panel(slide, x, y, w, h, fill=PANEL, radius=True):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid(); shape.fill.fore_color.rgb = rgb(fill)
    shape.line.fill.background()
    return shape


def add_bullets(slide, bullets, x, y, w, h, size):
    add_panel(slide, x, y, w, h)
    box = slide.shapes.add_textbox(Inches(x+.24), Inches(y+.24), Inches(w-.48), Inches(h-.48))
    tf = box.text_frame; tf.clear(); tf.word_wrap = True
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, text in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = "•  " + text; p.level = 0; p.space_after = Pt(14); p.font.name = "Aptos"; p.font.size = Pt(size); p.font.color.rgb = rgb(WHITE)
    return box


def build_presentation(profile):
    s = profile["summary"]
    slides = [
        ("Energy Estimation in Formula 1", "LATENTLAP  /  TELEMETRY → PHYSICS → MACHINE LEARNING", [
            "A practical estimate of braking energy from public car telemetry", "Example lap: 2026 Australian GP · Qualifying · RUS",
            "AMOGH BV  ·  4VV24CI015 (USN)", "CHINMAY A S  ·  4VV24CI029", "GANGADHAR R  ·  4VV24CI049"], None),
        ("The energy data we want is private", "THE PROBLEM", [
            "Battery state of charge is not published in ordinary timing feeds", "Exact MGU-K deployment and recovered electrical energy are unavailable",
            "Public telemetry still shows how the car slows and accelerates around the lap", "We turn observable signals into a clearly bounded estimate",
            "The output is a proxy—not a team energy trace"], "problem.png"),
        ("Start with what the car reports", "INPUT DATA", [
            "Speed · vehicle velocity in km/h", "Brake · braking input signal", "Throttle · accelerator input (%)", "Distance · position along the lap",
            "Gear and RPM add drivetrain context", "Example extract is spaced at 5 m"], "inputs.png"),
        ("Four evidence layers keep the result honest", "HOW TO READ THE OUTPUT", [
            "OBSERVED  ·  public telemetry channels", "ASSUMED  ·  car mass, recovery efficiency and power cap",
            "PHYSICS ESTIMATE  ·  braking kinetic-energy loss and recoverable proxy", "ML PREDICTION  ·  model estimate of the physics-derived proxy",
            "Each label describes a different kind of evidence"], "evidence.png"),
        ("From a lap trace to a lap estimate", "WORKFLOW", [
            "1  Load a committed FastF1 telemetry extract", "2  Convert speed to m/s; inspect brake and distance signals",
            "3  Detect braking events using configured thresholds", "4  Estimate kinetic-energy loss; apply recovery and power limits",
            "5  Aggregate by segment and optionally compare model predictions"], "workflow.png"),
        ("Physics turns speed loss into an energy estimate", "THE CORE CALCULATION", [
            "Convert speed:  v (m/s) = v (km/h) ÷ 3.6", "Kinetic energy:  KE = ½ × mass × speed²",
            "Braking loss:  ΔKE = ½ × mass × (v_before² − v_after²)",
            "Recoverable proxy:  min(ΔKE × assumed efficiency, power cap × braking time)",
            "Sum the detected braking-event estimates for a lap"], "formula.png"),
        ("Braking zones stand out in the speed trace", "DASHBOARD VIEW  /  OBSERVED SPEED + DETECTED EVENTS", [
            "Blue line: speed recorded along the lap", "Red bands: braking events detected by the energy calculator",
            "Event windows connect the observed trace to the physics estimate", "This is where the calculation is made—not a battery-charge trace"], "speed_braking.png"),
        ("The lap estimate is built corner by corner", "DASHBOARD VIEW  /  SEGMENT BREAKDOWN", [
            "Blue bars: kinetic-energy loss during braking", "Red bars: recoverable energy proxy after assumed limits",
            "Only segments with detected braking contribute", "The gap reflects recovery efficiency and the MGU-K power cap"], "segment_energy.png"),
        ("Machine learning estimates the same proxy", "RANDOM FOREST + XGBOOST", [
            "Models use lap-level telemetry and context features", "Target: physics-derived estimated recoverable energy (kJ)",
            "Braking-energy target fields are excluded from model inputs", "Grouped event / season evaluation reduces near-duplicate lap leakage",
            "Predictions remain estimates of the physics proxy"], "models.png"),
        ("Example result · Australian GP qualifying", "ONE SAVED EXTRACT  /  RUS  /  2026", [
            f"Braking kinetic-energy loss  ·  {s['total_braking_ke_loss_kj']:,.0f} kJ",
            f"Recoverable-energy proxy  ·  {s['estimated_recoverable_energy_kj']:,.0f} kJ  ({s['estimated_recoverable_energy_kj']/1000:.2f} MJ)",
            f"Detected braking events  ·  {s['braking_event_count']}",
            f"Recovery potential ratio  ·  {s['energy_recovery_potential_pct']:.1f}%",
            "Illustrative output under defaults; not measured electrical energy"], "results.png"),
        ("Assumptions matter as much as the formula", "INTERPRETATION & LIMITS", [
            "Example defaults: 805 kg · 65% recovery efficiency · 350 kW cap",
            "Fuel load, tyres, traffic, conditions and driving style affect braking",
            "Public signals cannot reveal actual battery state or exact recovered energy",
            "Efficiency and mass assumptions shape the proxy", "Use for structured comparison—not claims about team strategy"], "assumptions.png"),
        ("A transparent estimate from observable data", "TAKEAWAYS", [
            "Public telemetry gives us a useful view of braking behaviour",
            "Physics converts speed loss into a bounded energy proxy",
            "ML estimates that same proxy from broader lap features",
            "Next: broaden session coverage and compare model performance across events",
            "LatentLap  ·  Physics & Machine Learning"], "takeaways.png"),
    ]

    prs = Presentation(); prs.slide_width = Inches(13.333333); prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    for number, (title, kicker, bullets, image) in enumerate(slides, 1):
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid(); slide.background.fill.fore_color.rgb = rgb(NAVY)
        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(.55), Inches(.45), Inches(.08), Inches(.38))
        accent.fill.solid(); accent.fill.fore_color.rgb = rgb(RED); accent.line.fill.background()
        if number == 1:
            add_text(slide,.85,.48,11,.35,kicker,10,BLUE,True)
            add_text(slide,.85,1.12,5.2,1.2,title,32,WHITE,True)
            add_text(slide,.88,2.42,4.8,.7,"A transparent estimate from public telemetry",18,MUTED)
            add_panel(slide,.85,3.35,4.2,2.65)
            for i, line in enumerate(bullets):
                add_text(slide,1.1,3.55+i*.44,3.75,.37,line,11 if i>=2 else 12,WHITE,i>=2)
            add_panel(slide,5.28,1.38,7.22,4.7,PANEL2)
            slide.shapes.add_picture(str(ASSETS/"speed_braking.png"), Inches(5.4), Inches(1.59), width=Inches(6.98), height=Inches(4.25))
            add_text(slide,.85,6.45,7,.28,"LATENTLAP  ·  F1 INFERENCE & INTELLIGENCE",10,MUTED,True)
        else:
            add_text(slide,.85,.43,11.8,.28,kicker,10,BLUE,True)
            add_text(slide,.85,.82,11.8,.68,title,27,WHITE,True)
            add_bullets(slide,bullets,.85,1.75,4.15,4.85,13)
            add_panel(slide,5.25,1.75,7.25,4.85,PANEL2)
            slide.shapes.add_picture(str(ASSETS/image), Inches(5.38), Inches(2.03), width=Inches(6.98), height=Inches(4.25))
            caption = "Dashboard data / rendered for this slide" if number in (3,7,8) else "LatentLap energy estimation / project method"
            add_text(slide,5.48,6.38,6.8,.22,caption,9,MUTED)
            add_text(slide,.85,6.92,7,.22,"LATENTLAP  /  ENERGY ESTIMATION",9,MUTED,True)
            add_text(slide,11.75,6.88,.72,.28,f"{number:02d} / 12",9,MUTED,True,align=PP_ALIGN.RIGHT)
    prs.save(OUT)
    print(OUT)


if __name__ == "__main__":
    _, sample_df, result = load_example()
    render_dashboard_charts(sample_df, result)
    render_concept_visuals(sample_df, result)
    build_presentation(result)
