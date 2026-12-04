# Domain model

The domain model of Musibench is the following:

```mermaid
---
config:
    class:
        hideEmptyMembersBox: true
---
classDiagram
    class Dataset
    class DatasetSplit
    class MusicorpusPage
    class SubdivisionLevel
    class Model
    class PredictionSetup
    class Prediction
    class EvaluationSetup
    class Evaluation
    class Metric
    class MetricValue
    class Report

    Dataset "1" --> "*" DatasetSplit
    DatasetSplit "1" --> "*" MusicorpusPage

    DatasetSplit "1" --* "1" PredictionSetup : specifies
    Model "1" --* "1" PredictionSetup : specifies
    SubdivisionLevel "1" --* "1" PredictionSetup : specifies

    PredictionSetup "1" --> "1" Prediction : produces

    Prediction "1" --* "1" EvaluationSetup : specifies
    Metric "*" --* "1" EvaluationSetup : specifies

    EvaluationSetup "1" --> "1" Evaluation : produces

    Evaluation "1" *-- "*" Report : contains
    Evaluation "1" *-- "*" MetricValue : contains
```

**Dataset** is one [Musicorpus](https://github.com/OmniOMR/musicorpus) dataset (a filesystem folder with gold data).

**DatasetSplit** is a subset of a *Dataset*. Splits are defined in `splits.json` in the root of a dataset. By default, we evaluate on the `test` split as defined in the default `splits.json` file. That is what we mean, when we say "we evaluate on a dataset".

**MusicorpusPage** is one page of a Musicorpus dataset. See the [Musicorpus](https://github.com/OmniOMR/musicorpus) specification. It's a folder with data in a specific format.

**SubdivisionLevel** is a level at which you can look at data in a Musicorpus dataset. It is: Page, System, Grandstaff, Staff, StaffMeasure, SystemMeasure, GrandstaffMeasure.

**Model** is an OMR system capable of reading music notation (or some aspect of it). For the purposes of Musibench, it does not matter if it is a single neural network, a pipeline of many, or a designed and programmed computer-vision system. We call it all a *Model*. The characteristic property of a *Model* is that it accepts a *MusicorpusPage* with some data (say `image.jpg`) and produces some new data from it (say `transcription.musicxml`). It does this at any subdivision level (page or staff).

**PredictionSetup** aggregates all the information needed to create a *Prediction*. It specifies a *DatasetSplit*, *Model* and *SubdivisionLevel* to use.

**Prediction** is what a *Model* produces on the output, for a whole *DatasetSplit*. It's also a filesystem folder with data. It's also the exact result of a *PredictionSetup*.

**EvaluationSetup** aggregates all the information needed to create an *Evaluation*. It specifies the *Prediction* and the *Metrics* to compute on it.

**Evaluation** is an analysis of a *Prediction*. It is all the values of all applied *Metrics* for all the samples, aggregated reports and other metadata meant for user inspection. It's also the exact result of an *EvaluationSetup*.

**Metric** is a calculation comparing gold data with predicted data, resulting in a number. *Metric* refers to that abstract calculation, not the specific number. However, it is specific with respect to the data it comapres. Examples: `SER for LMX`, `mAP50 for COCO objects`, `F1 score for MuNG syntax link prediction`.

**MetricValue** is a specific number obtained by applying a *Metric* to a pair of gold and prediction data. It can be for one sample (page/staff) or it can be already aggregated (for page/dataset).

**Report** is a human-readable document (HTML or PDF) arranging all the computed *MetricValues* in an understandable form (starting with aggregates, looking at per-sample results, then median, extremes, visualizations).
