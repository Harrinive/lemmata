"""Build the offline reference from Markdown, PNGs and checked HDF5 data."""

import base64
import json
import re
import subprocess
from html import escape
from pathlib import Path

import h5py
import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "reference"
ORDER = [
    "C-01 A-01",
    "A-06 C-02 C-11 C-03 C-17 C-18 H-01",
    "A-02 C-04 A-05 C-06 A-10 H-02",
    "A-09 C-08 C-09 C-10 C-13 C-12 C-14 C-15 C-16",
    "Q-01 A-12 Q-02",
    "A-03 C-05 A-04 A-07 A-08 C-07",
]


def render(md):
    md = re.sub(r"\\(rm|bf) (\w+)", r"\\math\1{\2}", md)
    proc = subprocess.run(
        [
            "pandoc",
            "-f",
            "markdown+tex_math_dollars",
            "-t",
            "html5",
            "--math-method=mathml",
            "--wrap=none",
        ],
        input=md,
        capture_output=True,
        text=True,
        check=True,
    )
    if proc.stderr:
        raise ValueError(proc.stderr)
    return proc.stdout.strip()


def load_data():
    def read(name):
        with h5py.File(ROOT / "runs" / (name + ".h5")) as h:
            return {k: v[:] for k, v in h["results"].items()}, h["axes/frequency"][:]

    small, freqs = read("09_survey")
    large, repeat = read("12_basis")
    centers, band = read("10_charges")
    np.testing.assert_array_equal(freqs, repeat)
    np.testing.assert_array_equal(freqs[1:], band)
    with h5py.File(ROOT / "runs/14_order.h5") as h:
        first = h["results/parallel_first_occupation"][2:].reshape(2, -1)
        np.testing.assert_array_equal(h["results/frequency"][2:], np.tile(band, 2))
    out = {}
    for i, mode in enumerate(("charge", "transition")):
        rows = []
        for j, f in enumerate(band):
            row = {
                k: centers[mode + "_" + k][j]
                for k in (
                    "center",
                    "nearest_charge",
                    "nearest_excitation",
                    "center_excitation",
                    "gap",
                )
            }
            row.update(
                f=f,
                first=first[i, j],
                minimum=centers[mode + "_onset"][j, -1],
                contrast=np.median(small[mode + "_frequency_difference_at_10"][1 + j]),
            )
            for key, data in (("small", small), ("large", large)):
                row[key] = np.rint(data[mode + "_fraction"][1 + j] * 401).astype(int).tolist()
            rows.append(row)
        out[mode] = rows
    window, f = read("16_window")
    comparison = {}
    for mode in ("charge", "transition"):
        table = window[mode + "_cumulative"]
        comparison[mode] = [
            dict(f=fr, count=np.rint(counts * 4096).astype(int).tolist(),
                 separation=window[mode + "_median_separation"][i])
            for i, (fr, counts) in enumerate(zip(f, table))
        ]
    out["window"] = comparison
    return band, out


def figure(path, alt):
    encoded = base64.b64encode((ROOT / path).read_bytes()).decode()
    return (
        '<button type="button" class="fig" aria-label="Enlarge figure">'
        f'<img alt="{escape(alt)}" width="1710" height="1073" style="height:auto" '
        f'src="data:image/png;base64,{encoded}"></button>'
    )


def make_claims():
    claims = {}
    for file in (ROOT / "knowledge/claims").glob("*.md"):
        _, meta, body = file.read_text().split("---", 2)
        claims[file.stem] = (yaml.safe_load(meta), body.strip())
    ids = [cid for group in ORDER for cid in group.split()]
    assert sorted(ids) == sorted(claims)
    runs = [json.loads(line) for line in (ROOT / "runs/runs.jsonl").read_text().splitlines()]
    study = {
        fig: next(t.removeprefix("study:") for t in run["tags"] if t.startswith("study:"))
        for run in runs
        for fig in run["figures"]
    }
    notes, figures = [], []
    for group in ORDER:
        section = claims[group.split()[0]][0]["cluster"]
        notes.append(f"<h2>{escape(section)}</h2>")
        for cid in group.split():
            c, body = claims[cid]
            assert c["cluster"] == section
            title = escape(c["title"])
            archived = c.get("priority") == "archived"
            status = "Archived" if archived else ""
            if c["status"] in ("superseded", "refuted"):
                status += " · " + c["status"]
            badge = f'<b class="badge">{status}</b>' if status else ""
            notes.append(
                f'<details id="{cid}"><summary><span>{cid}</span>{badge}{title}</summary>'
                f'<div class="note">{render(body)}'
            )
            links = []
            for a in c.get("artifacts", []):
                if a["role"] == "figure":
                    path = a["file"]
                    ident = "fig" + cid[2:]
                    links.append(f'<a href="#{ident}">Open figure</a>')
                    figures.append(
                        f'<article id="{ident}"><div class="eyebrow">{escape(study[path])}</div>'
                        f"<h2>{badge}{title}</h2>{figure(path, c['summary'])}"
                        f'{render(c["summary"])}<a href="#{cid}">Read {cid}</a></article>'
                    )
                if a.get("arxiv_id"):
                    links.append(
                        f'<a href="https://arxiv.org/abs/{escape(a["arxiv_id"])}">'
                        f"{escape(a['label'].split(' · ')[0])}</a>"
                    )
            if links:
                notes.append('<p class="muted">' + " &nbsp; · &nbsp; ".join(links) + "</p>")
            for edge in c.get("edges", []):
                t = edge["target"]
                relation = edge["kind"].replace("_", " ").capitalize()
                notes.append(
                    f'<p class="edge">{relation} <a href="#{t}">{t} · '
                    f"{escape(claims[t][0]['title'])}</a></p>"
                )
            notes.append("</div></details>")
    return "\n".join(notes), "\n".join(figures)


def build():
    md = (ROOT / "answer.md").read_text()

    # A separate caption keeps the plot clean and gives the figure a text alternative.
    def embed(m):
        caption, path = m.groups()
        return (
            "<figure>"
            + figure(path, caption)
            + "<figcaption>"
            + escape(caption)
            + "</figcaption></figure>"
        )

    md = re.sub(r"!\[(.*?)\]\((runs/\w+.png)\)", embed, md)
    md = re.sub(r"\]\(runs/(\d\d)_\w+\.png\)", r"](#fig\1)", md)
    answer = render(md)
    notes, figures = make_claims()
    freqs, rows = load_data()
    options = "".join(
        f'<option value="{i}"{" selected" if f == 7.26 else ""}>{f:.2f} GHz</option>'
        for i, f in enumerate(freqs)
    )
    template = (HERE / "reader.template.html").read_text()
    values = dict(
        ANSWER=answer,
        FREQUENCIES=options,
        CLAIMS=notes,
        STUDIES=figures,
        DATA=json.dumps(rows, allow_nan=False, separators=(",", ":")),
    )
    html = re.sub(r"@([A-Z]+)@", lambda m: values[m.group(1)], template)
    assert "runs/" not in html
    (ROOT / "Readout.html").write_text(
        "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
    )


if __name__ == "__main__":
    build()
