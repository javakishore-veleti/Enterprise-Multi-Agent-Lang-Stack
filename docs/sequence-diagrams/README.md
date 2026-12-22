# API sequence diagrams

These diagrams show what happens for each API flow. PNG images are generated from the matching `.mmd` Mermaid sources.

## Shared gates

![Shared request gates](01-shared-gates.png)

## System and OWL reads

![OWL and ontology reads](02-owl-reads.png)

![Metrics and job polling](03-metrics-and-jobs.png)

## SPARQL

![POST /sparql](04-sparql-execute.png)

![POST /llm-query](05-nl-to-sparql.png)

![POST /llm-query/async](06-async-nl-to-sparql.png)

## Neo4j and Cypher

![Neo4j export, load, and health](07-neo4j-export-load-health.png)

![POST /sparql-to-cypher](08-sparql-to-cypher.png)

![POST /nl-to-cypher](09-nl-to-cypher.png)

![POST /execute-cypher](10-execute-cypher.png)

## Embeddings

![Embedding sync, health, and search](11-embeddings.png)

## SHACL

![SHACL validation](12-shacl.png)

## Multi-agent

![POST /agent/query](13-agent-query.png)

![POST /agent/resume](14-agent-resume.png)

![Async agent jobs, state, and memory](15-agent-async-state-memory.png)

## Enterprise

![Enterprise tenants, ontologies, and monitoring](16-enterprise-registry.png)

![Guardrails and hybrid search](17-enterprise-hybrid-guardrails.png)

![Workflows and evaluation](18-enterprise-workflows-eval.png)

## Documents

![Document upload and GraphRAG retrieve](19-documents.png)
