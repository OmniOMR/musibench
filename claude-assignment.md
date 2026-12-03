Check out Musibot (https://github.com/OmniOMR/musibot), which I have locally cloned at `~/ufal/musibot`. In this repository (`benchmarking-rig`) I want to set up the same toolchain, versioning, documentation structure.

Benchmarking rig is going to be a python codebase that when you clone it and set up properly (download gold data, prepare venv) it can be used to evaluate models. The data IO contract will be MusiCorpus, meaning the gold datasets have to be in that format and benchmarked models have to also produce MusiCorpus-compatible outputs.

The rig will be controlled through a CLI that can be run from the cloned repo, or even from other folder if needed. However, this repo assumes the codebase-folders and runtime-folders sit in the same root folder and the gitignore file ignores the runtime-folders.

The gold data sits in a folder `datasets/` under which MusiCorpus datasets are downloaded, say `datasets/UFAL.OmniOMR`.