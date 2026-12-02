# Paper: make (regenerate the data + build main.pdf); make data (only generate the CSVs); make clean
# Needs system packages: texlive-publishers (acmart), texlive-science (siunitx), latexmk
LATEXMK ?= latexmk
RUNS ?= ../local/runs

all: data main.pdf

data:
	python3 data/make_data.py $(RUNS) data

main.pdf: main.tex refs.bib $(wildcard sections/*.tex) $(wildcard data/*.csv)
	$(LATEXMK) -pdf -interaction=nonstopmode -halt-on-error main.tex

clean:
	$(LATEXMK) -C main.tex

.PHONY: all data clean
