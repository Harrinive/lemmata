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
    "A-06 C-02 C-11 C-03 C-18 H-01",
    "A-02 C-04 A-05 C-06 A-10 H-02",
    "A-09 C-08 C-14 C-09",
    "Q-01 C-16 C-15 A-07 A-12 Q-02",
    "A-03 C-05 A-04 A-08 C-07",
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
    with h5py.File(ROOT / "runs/16_window.h5") as h:
        freq = h["axes/frequency"][:]
        n = h["results/charge_first_ground_14"].shape[1]
        data = {}
        for mode in ("charge", "transition"):
            counts = np.rint(h[f"results/{mode}_cumulative"][:] * n).astype(int)
            separation = np.abs(h[f"results/{mode}_median_separation"][:])
            data[mode] = [
                {"f": fr, "count": row.tolist(), "separation": sep}
                for fr, row, sep in zip(freq, counts, separation, strict=True)
            ]
        return {"samples": n, "window": data}


def figure(path, alt):
    encoded = base64.b64encode((ROOT / path).read_bytes()).decode()
    return (
        '<button type="button" class="fig" aria-label="Enlarge figure">'
        f'<img alt="{escape(alt)}" width="1710" height="1073" style="height:auto" '
        f'src="data:image/png;base64,{encoded}"></button>'
    )


def make_claims(captions):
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
                    ident = "fig" + (cid[2:] if cid.startswith("C-") else cid.replace("-", ""))
                    source = "Coherent field · Illustration" if cid == "A-07" else study[path]
                    links.append(f'<a href="#{ident}">Open figure</a>')
                    figures.append(
                        f'<article id="{ident}"><div class="eyebrow">{escape(source)}</div>'
                        f"<h2>{badge}{title}</h2><figure>{figure(path, c['summary'])}"
                        f'<figcaption>{escape(captions[path])}</figcaption></figure>'
                        f'<a href="#{cid}">Read {cid}</a></article>'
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

    captions = {}
    for line in (ROOT / "runs/figures.jsonl").read_text().splitlines():
        row = json.loads(line)
        captions[row["fig_path"]] = row["caption"]

    # A separate caption keeps the plot clean and gives the figure a text alternative.
    def embed(m):
        alt, path, caption = m.groups()
        if path in captions and captions[path] != caption:
            raise ValueError(f"Answer and study captions differ for {path}")
        captions[path] = caption
        return (
            "<figure>"
            + figure(path, alt)
            + "<figcaption>"
            + escape(caption)
            + "</figcaption></figure>"
        )

    md = re.sub(r"!\[(.*?)\]\(((?:runs|illustrations)/\w+\.png)\)\n\n\*([^\n]+)\*", embed, md)
    md = re.sub(r"\]\(runs/(\d\d)_\w+\.png\)", r"](#fig\1)", md)
    answer = render(md)
    notes, figures = make_claims(captions)
    rows = load_data()
    template = (HERE / "reader.template.html").read_text()
    values = {
        "ANSWER": answer,
        "CLAIMS": notes,
        "STUDIES": figures,
        "DATA": json.dumps(rows, allow_nan=False, separators=(",", ":")),
    }
    html = re.sub(r"@([A-Z]+)@", lambda m: values[m.group(1)], template)
    assert "runs/" not in html and "illustrations/" not in html
    (ROOT / "Readout.html").write_text(
        "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
    )


if __name__ == "__main__":
    build()
