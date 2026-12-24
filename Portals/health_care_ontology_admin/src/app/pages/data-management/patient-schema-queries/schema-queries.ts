/** Read-only Neo4j queries for the multi-million schemas, grouped for the page. */

export interface SchemaQuery {
  title: string;
  purpose: string;
  cypher: string;
}

export interface SchemaQueryGroup {
  id: string;
  title: string;
  intro: string;
  queries: SchemaQuery[];
}

export const SCHEMA_QUERY_GROUPS: SchemaQueryGroup[] = [
  {
    id: 'schema-objects',
    title: 'Schema constraints and indexes',
    intro: 'What the Create schema buttons write to Neo4j.',
    queries: [
      {
        title: 'Patient and branch constraints',
        purpose: 'Shows the uniqueness constraints used by the multi-million patient schema.',
        cypher: `SHOW CONSTRAINTS YIELD name, labelsOrTypes, properties
WHERE name IN ['patient_id_unique', 'branch_code_unique']
RETURN name, labelsOrTypes, properties`,
      },
      {
        title: 'Patient branch index',
        purpose: 'Shows the index on Patient.branch_code.',
        cypher: `SHOW INDEXES YIELD name, labelsOrTypes, properties, state
WHERE name = 'patient_branch_code_idx'
RETURN name, labelsOrTypes, properties, state`,
      },
      {
        title: 'Concept constraint and vector index',
        purpose: 'Shows the concept name constraint and the vector index used for semantic search.',
        cypher: `SHOW CONSTRAINTS YIELD name, labelsOrTypes, properties
WHERE name = 'multi_million_ontology_concept_name_unique'
RETURN name, labelsOrTypes, properties
UNION ALL
SHOW INDEXES YIELD name, labelsOrTypes, properties, state
WHERE name = 'multi_million_ontology_concept_embeddings'
RETURN name, labelsOrTypes, properties, state`,
      },
      {
        title: 'Schema status records',
        purpose: 'Shows the status record each Create schema button writes, with its version and time.',
        cypher: `MATCH (m:SchemaMeta)
WHERE m.name IN ['multi_million_patient_schema', 'multi_million_ontology_embeddings']
RETURN m.name AS schema, m.version AS version, m.updated_at AS updated_at`,
      },
    ],
  },
  {
    id: 'patient-data',
    title: 'Patient data queries',
    intro: 'Multi-million patient records. Sample patients from the OWL file have a name but no patient_id, so these queries filter on patient_id.',
    queries: [
      {
        title: 'Patients loaded',
        purpose: 'Counts the multi-million patients in the graph.',
        cypher: `MATCH (p:Patient) WHERE p.patient_id IS NOT NULL
RETURN count(p) AS patients`,
      },
      {
        title: 'Patients per branch',
        purpose: 'Counts patients for each branch.',
        cypher: `MATCH (p:Patient)-[:AT_BRANCH]->(b:Branch)
WHERE p.patient_id IS NOT NULL
RETURN b.branch_code AS branch, count(p) AS patients
ORDER BY patients DESC`,
      },
      {
        title: 'Diagnoses across patients',
        purpose: 'Counts patients for each diagnosis code.',
        cypher: `MATCH (p:Patient)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
WHERE p.patient_id IS NOT NULL
RETURN d.code AS code, d.name AS diagnosis, count(p) AS patients
ORDER BY patients DESC`,
      },
      {
        title: 'Sample patient rows',
        purpose: 'Shows ten patients with their main fields.',
        cypher: `MATCH (p:Patient) WHERE p.patient_id IS NOT NULL
RETURN p.patient_id, p.first_name, p.last_name, p.branch_code, p.admitted_on
LIMIT 10`,
      },
    ],
  },
  {
    id: 'concepts',
    title: 'Ontology concept queries',
    intro: 'The multi-million copy of the ontology, stored as MultiMillionOntologyConcept nodes.',
    queries: [
      {
        title: 'Concepts and embeddings',
        purpose: 'Counts the concepts and how many have an embedding.',
        cypher: `MATCH (c:MultiMillionOntologyConcept)
RETURN count(c) AS concepts, count(c.embedding) AS embedded`,
      },
      {
        title: 'Concept names',
        purpose: 'Lists every concept name in order.',
        cypher: `MATCH (c:MultiMillionOntologyConcept)
RETURN c.name AS concept
ORDER BY concept`,
      },
    ],
  },
  {
    id: 'links',
    title: 'Diagnosis links',
    intro: 'Each diagnosis matched to its closest concept by the vector index. The score is stored on the relationship.',
    queries: [
      {
        title: 'Diagnosis to concept links',
        purpose: 'Lists every MAPS_TO relationship with its similarity score.',
        cypher: `MATCH (d:Diagnosis)-[r:MAPS_TO]->(c:MultiMillionOntologyConcept)
RETURN d.code AS code, d.name AS diagnosis, c.name AS concept, r.score AS score
ORDER BY score DESC`,
      },
    ],
  },
];
