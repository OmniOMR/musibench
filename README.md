# Musibench

Benchmarking rig for testing OMR models against [Musicorpus](https://github.com/OmniOMR/musicorpus)-compatible datasets. Comes with a built-in connector for models deployed to [Musibot](https://github.com/OmniOMR/musibot).


## Documentation

User documentation:

- [Setting up Musibench on your machine](docs/setting-up-musibench-on-your-machine.md)
- Performing prediction with local models
- Performing prediction with Musibot
- Evaluating a prediction

Design:

- [Who are the users](docs/who-are-the-users.md)
- [Domain model](docs/domain-model.md)

Interfaces:

- Prediction folder structure
- Metrics API

Technical documentation:

- [Rough edges](docs/rough-edges.md)


## Random ideas to incorporate

- We need the three sub-variants of OMR-NED (notes, context, lyrics) as defined in https://hal.science/hal-05545419v1/file/ICDAR_2026_Collabscore-3.pdf on page 13. They are implemented in https://github.com/collabscore/dataset
- [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) needs to be embedded for OMR-NED to work. Don't know if there are any techincal obstacles fitting it into our domain model.
- I'd like to attach reports for well-known models onto a release page on this github repo as PDFs. It should be a cca 2-10 page report, depending on the complexity of the model.
- Metric can be aggregated across levels (staff/page/dataset), therefore it needs aggregation logic. I'd rather do micro-averaging, rather than macro. So the accumulator for SER is the number of edits and the number of gold tokens. Then to get the metric for each aggregation level, just divide the two. No idea how that translates to OMR-NED.
- Pau Torras et al. introduced the Music Tree Notation (MTN) and the corresponding metric. I think it's this paper: https://arxiv.org/pdf/2312.12908 and this repo: https://github.com/CVC-DAG/comref-converter It would be nice to include the MTN metric among metrics, next to OMR-NED.
- Hajič and Mayer et al. introduced the TEDn metric (tree edit distance on MusicXML), implemented here: https://github.com/ufal/olimpic-icdar24 Would also be nice to include.
