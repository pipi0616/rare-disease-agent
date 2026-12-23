# MyGene2 patients, as preprocessed for SHEPHERD: an unchanged copy

`mygene2_5.7.22.txt` is a copy of one file of this dataset:

> Alsentzer E, Li MM, Kobren SN, Undiagnosed Diseases Network, Kohane IS, Zitnik M.
> *Deep Learning for diagnosing patients with rare genetic diseases.*
> Harvard Dataverse, version 3 (2022). DOI 10.7910/DVN/TZTPFL

In that dataset it is the file `patients/mygene2_patients/mygene2_5.7.22.txt` (Dataverse file 6689035).
The authors released the dataset under the CC0 1.0 licence, which allows this copy.

The file holds the 146 patients of MyGene2 (mygene2.org) who had a diagnosis with an OMIM number and one
causal gene in May 2022. Each line is one patient, as JSON: the patient's features as Human Phenotype
Ontology terms, the gene, the OMIM number and name of the disease, Orphanet codes and, for 54 patients, a
PubMed identifier.

Nothing in the file was changed. Its SHA-256 checksum is

    aed90dbd820f0619dd947f07197c97fb38e32bdd633ab07f094673176d1c90be

which is the checksum pinned for this file in `evals/datasets.toml` (`[mygene2.files]`), so it is byte for
byte the file that the evaluation read.

The copy is kept here so that the data can be reached when Harvard Dataverse cannot (the service was
unavailable from 22 December 2026). The code still downloads the file from Dataverse, as
`evals/datasets.toml` records. To use this copy instead, place it at `data/raw/mygene2/6689035/6689035`.
