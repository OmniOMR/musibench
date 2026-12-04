# Musibench

Benchmarking rig for testing OMR models against [Musicorpus](https://github.com/OmniOMR/musicorpus)-compatible datasets. Comes with a built-in connector for models deployed to [Musibot](https://github.com/OmniOMR/musibot).


## Documentation

User documentation:

- [Setting up Musibench on your machine](docs/setting-up-musibench-on-your-machine.md)
- [Performing prediction with local models](docs/performing-prediction-with-local-models.md)
- [Performing prediction with Musibot](docs/performing-prediction-with-musibot.md)
- [Evaluating a prediction](docs/evaluating-a-prediction.md)
- Comparing predictions

Design:

- [Who are the users](docs/who-are-the-users.md)
- [Domain model](docs/domain-model.md)

Interfaces:

- [Prediction folder structure](docs/prediction-folder-structure.md)
- [Metrics API](docs/metrics-api.md)

Technical documentation:

- [Rough edges](docs/rough-edges.md)


## Random ideas to incorporate

- I'd like to attach reports for well-known models onto a release page on this github repo as PDFs. It should be a cca 2-10 page report, depending on the complexity of the model.
- [`musicdiff`](https://github.com/gregchapman-dev/musicdiff) needs to be embedded for OMR-NED to work. Don't know if there are any technical obstacles fitting it into our domain model.
