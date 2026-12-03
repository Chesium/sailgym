"""Markdown -> LaTeX for ppo-sac-derivation.md:  python3 md2tex.py in.md > out.tex

shortcut: handles only what that file uses (#/##/### headings, one-line
paragraphs, `- ` lists, `>` quotes, pipe tables, one-line $$ blocks, **bold**,
*italic*, `code`, $math$). Switch to pandoc if the notes need more.
"""

import itertools
import re
import sys

PREAMBLE = r"""% Generated from ppo-sac-derivation.md by md2tex.py. Edit the Markdown, then `make derivation`.
\documentclass[10pt,a4paper]{article}
\usepackage[margin=2cm]{geometry}
\usepackage[T1]{fontenc}\usepackage{lmodern}% vector fonts; plain T1 falls back to bitmaps here
\usepackage{amsmath,amssymb,booktabs,tabularx,parskip}
\usepackage[hidelinks]{hyperref}
\newcommand{\lt}{<}\newcommand{\gt}{>}% KaTeX names used in the Markdown
\DeclareUnicodeCharacter{2212}{\textminus}\DeclareUnicodeCharacter{2192}{\textrightarrow}
\setcounter{secnumdepth}{0}% the headings carry their own numbers
\renewcommand{\arraystretch}{1.3}
\begin{document}
"""
KINDS = (("h", "#"), ("tbl", "|"), ("li", "- "), ("bq", ">"), ("math", "$$"))


def inline(s: str) -> str:
    keep: list[str] = []

    def stash(m: re.Match) -> str:
        keep.append(m.group(0))
        return f"\x00{len(keep) - 1}\x00"

    def restore(m: re.Match) -> str:
        t = keep[int(m.group(1))]
        return t if t[0] == "$" else "\\texttt{" + re.sub(r"([%&#_{}])", r"\\\1", t[1:-1]) + "}"

    s = re.sub(r"`[^`]*`|\$[^$]+\$", stash, s)  # code and math pass through untouched
    s = re.sub(r"([%&#_])", r"\\\1", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)
    s = re.sub(r"\*(.+?)\*", r"\\emph{\1}", s)
    return re.sub("\x00(\\d+)\x00", restore, s)


def kind(line: str) -> str:
    if not line.strip():
        return "blank"
    return next((k for k, p in KINDS if line.startswith(p)), "p")


def convert(md: str) -> str:
    out = [PREAMBLE]
    for k, group in itertools.groupby(md.split("\n"), kind):
        g = list(group)
        if k == "h":
            for line in g:
                level, title = line.split(" ", 1)
                cmd = {"#": "\\title{%s}\\date{}\\maketitle", "##": "\\section{%s}"}
                out.append(cmd.get(level, "\\subsection{%s}") % inline(title))
        elif k == "math":
            out += ["\\[" + line.strip()[2:-2] + "\\]" for line in g]
        elif k == "li":
            out += ["\\begin{itemize}", *("\\item " + inline(x[2:]) for x in g), "\\end{itemize}"]
        elif k == "bq":
            out += ["\\begin{quote}", *(inline(x[1:].strip()) for x in g), "\\end{quote}"]
        elif k == "tbl":
            rows = [x.strip().strip("|").split("|") for x in g if set(x) - set("|-: ")]
            rows = [" & ".join(inline(c.strip()) for c in r) + " \\\\" for r in rows]
            cols = "@{}l" + ">{\\raggedright\\arraybackslash}X" * g[0].count("|", 2) + "@{}"
            out += [f"\\begin{{tabularx}}{{\\linewidth}}{{{cols}}}\\toprule", rows[0], "\\midrule"]
            out += [*rows[1:], "\\bottomrule\\end{tabularx}"]
        else:
            out.append(inline(" ".join(g)) if k == "p" else "")
    tex = "\n".join(out) + "\n\\end{document}\n"
    tex = re.sub(r"\n\n+(\\\[)", r"\n\1", tex)  # a display belongs to the paragraph above it
    assert not re.search(r"\x00|\*\*|\$\$", tex), "unconverted Markdown left in the output"
    return tex


if __name__ == "__main__":
    sys.stdout.write(convert(open(sys.argv[1], encoding="utf-8").read()))
