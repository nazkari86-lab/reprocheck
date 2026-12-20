# ReproCheck · Science and Data

**Which model wins when image IDs are missing?** The defense follows one
public numbering discrepancy, then tests the shared-matching hypothesis.
The nine-page science report has native Word footnotes. Sections 6 and 7
study what happens if the predictions themselves are out of order. Open the English version for
the competition. The Russian version is for preparation.

| Material | English | Русский |
| --- | --- | --- |
| All pairs, offline | [Comparison matrix](Explore.html) | [Матрица всех пар](Explore.html) |
| Interactive slides | [Download HTML](Defense/ReproCheck-EN.html) | [Скачать HTML](Defense/ReproCheck-RU.html) |
| Editable main slides | [PowerPoint](Defense/ReproCheck-EN.pptx) | Earlier editable English version of the main talk |
| Slides for printing | [PDF](Defense/ReproCheck-EN.pdf) | [PDF](Defense/ReproCheck-RU.pdf) |
| Script and jury questions | [Notes](Defense/Notes-EN.pdf) | [Речь и вопросы](Defense/Notes-RU.pdf) |
| Scientific paper | [Word](Paper/ReproCheck-EN.docx) · [PDF](Paper/ReproCheck-EN.pdf) | [Word](Paper/ReproCheck-RU.docx) · [PDF](Paper/ReproCheck-RU.pdf) |
| Stand and handout | [A1 poster](Stand/Poster-A1-EN.pdf) · [A4 handout](Stand/Handout-A4-EN.pdf) | English print set |
| Three-minute talk | [MP4](Defense/Talk-EN.mp4) and [SRT](Defense/Talk-EN.srt) | [MP4](Defense/Talk-RU.mp4) и [SRT](Defense/Talk-RU.srt) |
| Slide preview | [English](Defense/Preview-EN.jpg) | [Русский](Defense/Preview-RU.jpg) |
| Original two-minute demonstration | [Silent MP4](Defense/Film-EN.mp4) · [English SRT](Defense/Film-EN.srt) | English film |

Download the raw HTML file and open it in a browser. The presentation works
offline. Arrow keys advance, F enters full screen, N shows notes, M opens
contents, Z enlarges an application capture and Q jumps to the eight backup
slides. L switches languages. P starts the timed main presentation. The first 17 slides take about
5 minutes 41 seconds in English and 4 minutes 45 seconds in Russian. T
switches to a three-minute script before playback. The films are silent, with
subtitles. The two-minute demonstration and the editable PowerPoint preserve
the earlier main experiment. The new analysis is in the interactive decks
and their PDFs.

On slide 4, click a prediction or press 1–4 to change it. Use D on slides
5, 7 and 8 to change the answer key. R resets the current example. V opens
the original Studio captures on slides 3–5, 13, 16 and 20. Use Z to zoom
and Esc to return. The examples preserve the original 0.60 screenshots.

* **11**. Press D to compare only distinct prediction columns.
* **12**. Press D once to let 115 classes lose pairing, then again for
  116. For columns 1 and 6 the upper bound changes from −3 to +6.
* **19**. Press D to compare all 102 columns with the 92 distinct ones
  at different limits on the number of unpaired classes.
* **24**. Press D for the three-row sensitivity command. The first two
  commands verify the original pairing. Releasing block 2 allows either winner.

N opens the script, sources and a downloadable evidence archive. The
archive includes a supplementary check of all 5,366,000 class intervals
using both solvers and the same pinned inputs. To repeat it, copy
`Verification/Extra-check.py` into a checkout and follow its instructions.
The 26-slide edition remains available in the [v0.61.0 release](https://github.com/nazkari86-lab/reprocheck/releases/tag/v0.61.0).

## Проверка результатов

В обеих версиях 17 основных слайдов и 8 ответов на вопросы. Клавиша M
открывает оглавление, N показывает текст защиты, Q возвращает с вопросов.
На слайде 12 нажмите D дважды, чтобы увидеть порог между 115 и 116 классами.
На слайде 19 клавиша D показывает, сколько сравнений остаются однозначными
после потери парности. На слайде 24 она открывает команду проверки на трёх
строках. Разделы 6 и 7 статьи содержат методику и результаты этого опыта.

## Reproduce the results

[Example files and tables](Defense/ReproCheck-Evidence.zip) /
[New experiment](../../benchmarks/pairing_stress/) /
[All 1,001 budgets](../../benchmarks/pairing_stress/curve.csv) /
[First loss for every pair](../../benchmarks/pairing_stress/thresholds.csv)

From the top directory of the extracted **study ZIP**, run the first
command with Python 3.11–3.14. It verifies the 5,151 loss thresholds and
1,001 rows of the sensitivity curve using the standard library. The second
command requires ReproCheck 0.61.0 and its runtime dependencies installed.
It checks the pair table, 78 controlled audits and label exchanges using
archived endpoints and original tsml-eval predictions.

```sh
python -I benchmarks/pairing_stress/replay.py
python -I benchmarks/infomatrix_2027/replay.py
```

Both commands work offline once installed. Recomputing the endpoints from
raw ImageNet predictions and auditing the numbering require the full
checkout and the pinned external inputs. The classroom pilot still has
zero participants.


[All 5,151 pairs](../../benchmarks/infomatrix_2027/pairs.csv) ·
[Both public panels](../../benchmarks/infomatrix_2027/numbering.csv) ·
[78 controlled audits](../../benchmarks/infomatrix_2027/controls.csv) ·
[Label exchanges](../../benchmarks/infomatrix_2027/swaps.csv) ·
[Full protocol and replay](../../benchmarks/infomatrix_2027/)

The hand example is [shared-three.csv](../../examples/shared-three.csv).
Use [undecided.csv](../../examples/undecided.csv) to demonstrate why the
tool must sometimes leave the decision open. ReproCheck Studio accepts
both on its Research lab tab. The classroom workspace accepts single-audit
JSON files. It checks internal consistency only.

## Scope and authorship

The primary inputs were already known before the local protocol. The two
computational implementations share input files. The [timed human
pilot](../../benchmarks/reviewer_pilot/) has **zero participants** and
contains designed cases. None of these materials attests competition entry,
acceptance or external validation.

OpenAI Codex and ChatGPT assisted substantially in design, implementation,
test construction, analysis, documentation, translation and presentation
design. Data provenance, exact code revision and the limits of the results
are documented in the paper. The presentation uses captures of the running
software and original browser-native graphics. No generative image model
was used. The participant and supervisor must review and accurately describe
the participant’s own contribution before submission.
