# Who are the users

Musibench is used exclusively by OMR researchers. They come with different evaluation needs, but share the same goal:

- They have developed some OMR system (we call a *Model*)
- They want to know how good it is (and compare it with other systems)
- They want to know where it makes mistakes to focus their future efforts

What differs between them is the architecture of their OMR system. It differs in:

- The output format it produces (MusicXML, **kern, MEI)
- The subdivision level at which the output is produced (page, system, staff, grandstaff)
- The internal intermediate results the OMR system produces (object-detection model produces bounding boxes — mAP is a metric that is interesting; image-to-sequence model produces token sequences — Symbol Error Rate (SER) is a metric that is interesting; it may or may not produce [layout information](https://github.com/OmniOMR/musicorpus/blob/main/spec/musicorpus-specification.md#layoutjson-))
- How the model is deployed and run (locally via a CLI, remotely at Musibot)
- Whether the model's CLI supports the Musicorpus format natively


## Comparison usecase

If the researcher wants to compare their model with some other model, they choose a dataset to do the comparison on, an encoding that both models can produce, a metric that both models support, and a subdivision level that both models support. Musibench computes the metric aggregated over the dataset to give a single number for each model, in each model's report. The researcher compares the reports side by side. (A dedicated comparison of two models, showing on which samples one beats the other, is deferred to v2, see [Rough edges](rough-edges.md#v2-features).)

The chosen subdivision and metric will depend on the model architecture and purpose. Here are some examples:

- *Full-page transcription system* — The encoding will be some well-known music notation format (MusicXML, MEI, **kern), the metric will be [OMR-NED](https://arxiv.org/html/2506.10488v1), the subdivision level will be a page.
- *Staff-level image-to-sequence model* — Same as above, except the subdivision level is a staff.
- *Layout detection system* — The encoding will be the `layout.json` COCO file from the Musicorpus specification, the metric will be mAP50 and/or mAP50-95, the subdivision level is a page.
- *Object detection system* — Similar as above, only using the `coco-object-detection.json` files.

Both models must have been evaluated at the same subdivision level. A staff-level model aggregated per page is not comparable with a page-level model evaluated per page (the staff-level model only sees the staves present in the gold data, and is spared the layout analysis).


## Inspection usecase

If the researcher wants to improve their model, they need to know where it makes mistakes. In the usecase, there is only one model that we evaluate. Again, a dataset is chosen to evaluate the model's performance against.

One question regards the end-to-end performance, meaning, if the model is a pipeline with many steps, we are only interested in the OMR-NED values for, say, MusicXML files. Now the sub-questions are:

- What is the metric value for each individual page, which pages are the worst?
- We know the dataset-wide metric value (micro average), but what is the median? What is min/max or 90th percentiles? Maybe the whole distribution as a chart?
- We want to *see* the prediction for these interesting pages (median, best, worst) to qualitatively assess it; to see where in the page the model makes mistakes.
- On which samples did the model fail completely (produced nothing), and why?
- How long did the prediction take?

Second question regards intermediate internal predictions (LMX, layout, or object detection). There, it is the same as before, we only swap the metric (SER, mAP50) and ask for the same quantitative analysis. For the qualitative one (seeing the prediction), we need a different visualisation method. Also, different metrics could yield different insights — e.g. with SER we can ask "Which tokens are most often included in edits?" and do a frequency analysis. Some of these metrics only make sense during the development of one model and not for comparison with other models (e.g. SER for LMX — another model may use a different tokenization). We call them *introspection metrics*.


## Observations

- **Models do not cross subdivision levels** — Even if a page-level model is a pipeline that then internally produces staff-level crops and predictions; we only evaluate it at the page level (MusicXML and `layout.json`), because the predicted staves may not align with the gold staves so we cannot easily compare them. A page-level model is evaluated at the page level only. If the user wants to see the staff-level performance, they need to take this staff-level sub-model as a separate model and run a separate staff-level evaluation. So we can define this evaluation level as the "sample" level — meaning, "what is the level that we treat as our I/O samples?".

- **There is only one sample level** — follows from the previous observation. Metric values are computed per sample and then aggregated over groups of samples: for a staff-level model, per staff, per page, and over the whole dataset; for a page-level model, per page and over the whole dataset. Aggregation never requires the model to produce anything at another level.

- **Models receive dataset files as-is** — The input of a model is a set of files from the gold sample folder (typically `image.jpg`), unmodified. Musibench does not prepare modified inputs (e.g. MuNG with the links stripped, COCO with the labels stripped) and does not feed gold data from other levels (oracle layout). A component that needs such inputs (a MuNG link predictor, an object classifier) is evaluated by its author in their own setup, or wrapped into a pipeline that starts from the image.

- **Metric names must be very specific** — "recall" is not enough. Recall for what? MuNG link prediction? Object detection? Note-pitch prediction? A metric must be named more specifically. Same with SER. SER for what tokenization? "SER for LMX" is descriptive enough.

- **Some metrics cross between files** — If the gold data is in MEI, but prediction is in MusicXML, the musicdiff's implementation of OMR-NED can handle that. But it means that we cannot say that a metric compares the same file name in gold and prediction. This filename must be chosen for each metric when doing evaluation and the metric only defines a list of file names it accepts.

- **A failure is a 100% error** — If a model produces nothing for a sample (or produces an unparseable file), the user of that model has to transcribe the whole sample manually. So a failed sample is scored as an empty prediction, never excluded. Failures are additionally counted, so they are visible on their own.


## Non-goals

- **Evaluating models that need modified or oracle inputs** — see the observation above.
- **One number across multiple datasets** — not a research practice; each dataset is evaluated and reported separately.
