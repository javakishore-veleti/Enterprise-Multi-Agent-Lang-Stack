# 03 Patient batch populate

Sequence diagram for loading staged patient batches into Neo4j. The middleware generation job (or `scripts/generate_patient_batches.py`, run by hand) writes batch folders named `YYYY-MM-DD-HH-MM-SS`, each holding files of at most 10,000 patient records. A user selects pending folders on the Populate page. The populate job loads each folder into Neo4j with an in-process loader in the middleware, async, then links diagnoses, then archives the folder.

All endpoints are under `/v2`.

| File | Use |
|------|-----|
| `patient-batch-populate-sequence.svg` | Rendered image, shown below |
| `patient-batch-populate-sequence.drawio` | Editable source. Open in [draw.io](https://app.diagrams.net) (File → Open) |

![Patient batch populate sequence](patient-batch-populate-sequence.svg)

Source: `services/patient_batch_generator.py`, `scripts/generate_patient_batches.py`, `routers/v2_patients_data.py`, `services/patients_data.py`, `services/patient_loader.py`.

Notes:
- Staging defaults to `~/runtime_data/Enterprise_AI_HealthCare_Ontology_App/Datasets/Raw/Patients_Data/Staging_Location`. A user can override it with a local folder, `s3://` or `azure://`.
- Archive destination: `~/runtime_data/Enterprise_AI_HealthCare_Ontology_App/Archived/Raw/PatientsData/Neo4j-Ingest` for local staging. For S3 and Azure it is the `Archived/Raw/PatientsData/Neo4j-Ingest` prefix in the same bucket or container.
- The in-process loader writes with `MERGE`, so re-running it on the same folder does not duplicate nodes.
- After a successful ingest, each diagnosis is linked to its closest ontology concept with `MAPS_TO`. The folder is archived only after the linking succeeds.
- A failed ingest or link keeps the folder in staging, and its job message shows the error. A retry is safe because every write uses `MERGE`.
- Relationship types use underscores (`AT_BRANCH`, `HAS_DIAGNOSIS`). The original sample load writes `HASDIAGNOSIS` without an underscore.

## Multi-million patient data in Neo4j

Sample patients from the OWL file also use the `Patient` label, but they have a `name` and no `patient_id`. The multi-million records always have a `patient_id`, so filter on it.

```cypher
// How many multi-million patients are loaded
MATCH (p:Patient) WHERE p.patient_id IS NOT NULL
RETURN count(p) AS patients
```

```cypher
// Patients per branch
MATCH (p:Patient)-[:AT_BRANCH]->(b:Branch)
WHERE p.patient_id IS NOT NULL
RETURN b.branch_code AS branch, count(p) AS patients
ORDER BY patients DESC
```

```cypher
// Diagnoses across the multi-million patients
MATCH (p:Patient)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
WHERE p.patient_id IS NOT NULL
RETURN d.code AS code, d.name AS diagnosis, count(p) AS patients
ORDER BY patients DESC
```

```cypher
// Sample rows
MATCH (p:Patient) WHERE p.patient_id IS NOT NULL
RETURN p.patient_id, p.first_name, p.last_name, p.branch_code, p.admitted_on
LIMIT 10
```

**Check the links** (read-only). Each `MAPS_TO` relationship carries the similarity score:

```cypher
MATCH (d:Diagnosis)-[r:MAPS_TO]->(c:MultiMillionOntologyConcept)
RETURN d.code AS code, d.name AS diagnosis, c.name AS concept, r.score AS score
ORDER BY score DESC
```
