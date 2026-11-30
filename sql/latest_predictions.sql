-- What were the latest predictions, and from which inputs?
\set ON_ERROR_STOP on

SELECT
    o.created_at AS predicted_at,
    k.client_name,
    o.score,
    o.alert,
    o.model_version,
    i.id AS input_id,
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
    i.domaine_etude
FROM model_outputs AS o
JOIN model_inputs AS i ON i.id = o.input_id
LEFT JOIN api_keys AS k ON k.id = i.api_key_id
ORDER BY o.created_at DESC, o.id DESC
LIMIT 20;
