# Relation Toolkit Research Engine

The toolkit turns supplied research entities, relationships, and citations into a validated knowledge-graph package.

## Quick start

```bash
python -m relation_toolkit validate examples/research-graph.example.json
python -m relation_toolkit summary examples/research-graph.example.json
python -m relation_toolkit path examples/research-graph.example.json N1 N3
python -m relation_toolkit build examples/research-graph.example.json --output ./graph-package
python -m unittest discover -s tests -v
```

The graph validator checks unique IDs, source references, relation endpoints, supported relation types, HTTPS source references, and confidence ranges. The package contains normalized graph data, a readable report and a SHA-256 manifest.

The toolkit does not crawl sources or prove that a relationship is factually true. Evidence must be supplied and reviewed by the researcher.
