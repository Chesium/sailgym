# Build the slides. Figures come from ../ese3990/figs and the midterm deck;
# nothing is regenerated (see script.md).
#   make        build/main.pdf, without the grey source notes (the default)
#   make notes  build/main-notes.pdf, with them
#   make derivation  build/ppo-sac-derivation.pdf, the PPO/SAC review notes
LATEXMK = latexmk -pdf -outdir=build -interaction=nonstopmode -halt-on-error

build/main.pdf: main.tex
	$(LATEXMK) main.tex

.PHONY: notes clean derivation
# The Markdown is the source; the .tex is generated from it.
derivation: build/ppo-sac-derivation.pdf
ppo-sac-derivation.tex: ppo-sac-derivation.md md2tex.py
	python3 md2tex.py $< > $@.tmp && mv $@.tmp $@
build/ppo-sac-derivation.pdf: ppo-sac-derivation.tex
	$(LATEXMK) $<

notes: build/main-notes.pdf
build/main-notes.pdf: main.tex
	$(LATEXMK) -jobname=main-notes -usepretex='\def\withnotes{}' main.tex

clean:
	rm -rf build
