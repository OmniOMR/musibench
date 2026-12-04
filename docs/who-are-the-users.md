# Who are the users

Musibench is used exclusively by OMR researchers. They come with different evaluation needs, but share the same goal:

- They have developed some OMR system (we call a *Model*)
- They want to know how good it is (and compare it with other systems)
- They want to know were it makes mistakes to focus their future efforts

What differs between them is the architecture of their OMR system. It differs in:

- The output format it produces (MusicXML, **kern, MEI)
- The subdivision level at which the output is produced (page, system, staff, grandstaff, staff measure, system measure)
- The internal intermediate results the OMR system produces (object-detection model produces bounding boxes — mAP is a metric that is interesting; image-to-sequence model produces token sequences — Symbol Error Rate (SER) is a metric that is interesting; it may or may not produce [layout information](https://github.com/OmniOMR/musicorpus/blob/main/spec/musicorpus-specification.md#layoutjson-))
- How the model is deployed and run (locally via a CLI, remotely at Musibot)
- Whether the model's CLI supports the Musicorpus format natively


## Comparison usecase

If the researcher wants to compare their model with some other model, they choose a dataset to do the comparison on, an encoding that both models can produce, a metric that both models support, and a subdivision level that both models support. Musibench then computes the metric aggregated over the dataset to give a single number for each model.

The chosen subdivision and metric will depend on the model architecture and purpose. Here are some examples:

- *Full-page transcription system* — The encoding will be some well-known music notation format (MusicXML, MEI, **kern), the metric will be [OMR-NED](https://arxiv.org/html/2506.10488v1), the subdivision level will be a page.
- *Staff-level image-to-sequence model* — Same as above, except the subdivision level is a staff.
- *Layout detection system* — The encoding will be the `layout.json` COCO file from the Musicorpus specification, the metric will be mAP50 and/or mAP50-95, the subdivision level is a page.
- *Object detection system* — Similar as above, only using the `coco-object-detection.json` files.
- *MuNG link predictor* — Encoding will be `transcription.mung`, except the links are re-assigned by the model, metric can be precision/recall/F1 score, subdivision likely page-level.
- *Object classifier* — Encoding will be `coco-object-detection.json`, except the class labels for individual objects are re-assigned by the model, metric can be accuracy, subdivision likely page-level.


## Inspection usecase

If the researcher wants to improve their model, they need to know where it makes mistakes. In the usecase, there is only one model that we evaluate. Again, a dataset is chosen to evaluate the model's performance against.

One question regards the end-to-end performance, meaning, if the model is a pipeline with many steps, we are only interested in the OMR-NED values for, say, MusicXML files. Now the sub-questions are:

- What is the metric value for each individual page, which pages are the worse?
- We know the dataset-wide metric value (micro/macro average), but what is the median? What is min/max or 90th percentiles? Maybe the whole distribution as a chart?
- We want to *see* the prediction for these interesting pages (median, best, worst) to qualitatively assess it; to see where in the page the model makes mistakes.

Second question regards intermediate internal predictions (lmx, layout, object detection, or MuNG). There, it is the same as before, we only swap the metric (SER, mAP50, F1) and ask for the same quantitative analysis. For the qualitative one (seeing the prediction), we need a different visualisation method. Also, different metrics could yield different insights — e.g. with SER we can ask "Which tokens are most often included in edits?" and do a frequency analysis.


## Observations

- **Models do not cross subdivision levels** — Even if a page-level model is a pipeline that then internally produces staff-level crops and predictions; we only evaluate it at the page level (MusicXML and `layout.json`), because the predicted staves may not align with the gold staves so we cannot easily compare them. A page-level is evaluated at the page-level only. If the user wants to see the staff-level performance, they need to take this staff-level sub-model as a separate model and run a separate staff-level evaluation. So we can define this evaluation level as the "sample" level — meaning, "what is the level that we treat as our I/O samples?".

- **There is only one analysis subdivision level** — this is the "sample level", follows from the previous observation. This also follows from the requirements where we "inspect per page" (which makes sense for a page-level model), but for a staff-level model we can inspect per-staff instead.

- **Metric names must be very specific** — "recall" is not enough. Recall for what? MuNG link prediction? Object detection? Note-pitch prediction? A metric must be named more specifically. Same with SER. SER for what tokenization? "SER for LMX" is descriptive enough.

- **Some metrics cross between files** — If the gold data is in MEI, but prediction is in MusicXML, the musicdiff's implementation of OMR-NED can handle that. But it means that we cannot say that a metric compares the same file name in gold and prediction. This filename must be chosen for each metric when doing evaluation and the metric only defines a list of file names it accepts.
