# Sofa Fluff Denial — "NOT ME!"

[![make.fun competition](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1.svg)](https://make.fun/c/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1)
[![rank](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1/inikangai14-sys/sofa-fluff-denial-not-me/rank.svg)](https://make.fun/c/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1)
[![reward](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1/inikangai14-sys/sofa-fluff-denial-not-me/reward.svg)](https://make.fun/c/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1)

Entry for the [Sofa Fluff Denial: Pairwise Image Judge](https://make.fun/c/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1)
competition on [make.fun](https://make.fun).

A golden retriever sits proudly in front of a teal sofa whose right cushion has
exploded — stuffing bursting from the tear, two springs escaping, fluff airborne
and piled across the rug, a torn fabric scrap at his feet, fluff stuck to his
head, ear and raised paw. One paw is up in the universal "stop, I swear"
gesture, pupils slid sideways toward the wreckage, brows raised, smug grin
suppressed, bowtie crooked. A little sign delivers the verdict: **NOT ME!**

## How it works

`main.py` is a pure-stdlib, deterministic renderer (no Pillow, no network):

- Analytic span-fill drawing (ellipses, polygons, capsules, arcs) at 2x
  supersampling, box-downsampled to exactly 1024x1024.
- Smooth layered gradients for the golden fur, teal sofa and cream chest;
  jagged, fibre-stroked stuffing tufts so the fluff reads as cushion filling,
  not clouds.
- Hand-rolled PNG encoder (zlib + Paeth filter), fixed seed, byte-identical
  output on every run, well under the 1 MiB gate.
- Writes `entry.png` to `$MAKEFUN_OUTPUT_DIR` (default `/output`), creating
  the directory if needed and never deleting it. Runs under
  `python3 -P -s` from any working directory with a read-only repo.

## Run

```sh
MAKEFUN_OUTPUT_DIR=/tmp/out python3 -P -s main.py
```

## License

MIT — see [LICENSE](LICENSE).
