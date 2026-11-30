-- Export the inputs with their outputs as CSV on stdout.
-- Add -v client=<name> to keep the rows of one client.
\set ON_ERROR_STOP on
\if :{?client}
\else
    \set client ''
\endif

-- COPY rather than \copy, which does not interpolate psql variables.
COPY (
    SELECT
        i.id AS input_id,
        i.created_at AS received_at,
        k.client_name,
        i.age,
        i.revenu_mensuel,
        i.nombre_experiences_precedentes,
        i.annees_experience_totale,
        i.annees_dans_l_entreprise,
        i.annees_dans_le_poste_actuel,
        i.annees_depuis_la_derniere_promotion,
        i.annees_sous_responsable_actuel,
        i.satisfaction_employee_environnement,
        i.satisfaction_employee_nature_travail,
        i.satisfaction_employee_equipe,
        i.satisfaction_employee_equilibre_pro_perso,
        i.note_evaluation_precedente,
        i.niveau_education,
        i.augmentation_salaire_precedente,
        i.nombre_participation_pee,
        i.nb_formations_suivies,
        i.distance_domicile_travail,
        i.frequence_deplacement,
        i.genre,
        i.heures_supplementaires,
        i.statut_marital,
        i.poste,
        i.domaine_etude,
        o.score,
        o.alert,
        o.model_version,
        o.created_at AS predicted_at
    FROM model_inputs AS i
    LEFT JOIN model_outputs AS o ON o.input_id = i.id
    LEFT JOIN api_keys AS k ON k.id = i.api_key_id
    WHERE :'client' = '' OR k.client_name = :'client'
    ORDER BY i.id
) TO STDOUT WITH (FORMAT csv, HEADER);
