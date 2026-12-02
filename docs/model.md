# Model

The origin, inputs, performance, versioning, maintenance and limits of the attrition model.

## Origin

The model is the final model of project 4, trained on the HR data of TechNova Partners, a
fictional IT consulting firm. It is a CatBoost classifier in a scikit-learn pipeline.

The data is split into a training set of 1,176 employees and a test set of 294, or 20%, stratified
on the outcome with random state 42. The pipeline is fitted on the training set only. The
hyperparameters are listed under `catboost_params` in
[attrition_metadata.json](../models/attrition_metadata.json).

CatBoost was selected in project 4 by 5-fold cross-validation. At a minimum recall of 75%, it
reached a precision of 41%, against 38% for the tuned logistic regression and 28% for a business
rule that flags every employee who works overtime or has at least two satisfaction scores at 1.

## Inputs

The API receives 24 raw employee fields, shown in the
[request body](api.md#endpoints). [features.py](../src/oc_p05_attrition_ml_deployment/features.py)
computes five derived features from them, row by row:

- `satisfaction_lows`: number of the four satisfaction scores equal to 1, capped at 3.
- `career_share_in_company`: years in the company divided by the total years of experience.
- `role_share_of_tenure`: years in the current role divided by the years in the company.
- `promotion_wait_share`: years since the last promotion divided by the years in the company.
- `years_per_employer`: total years of experience divided by the number of previous employers,
  counted as at least 1.

When their denominator is 0, the first two shares are 1 and the promotion wait share is 0.

`annees_dans_le_poste_actuel` and `annees_depuis_la_derniere_promotion` are then dropped: the
model receives them only through the derived features. The pipeline therefore takes 27 columns,
the 22 remaining raw fields and the five features.

The encoding is part of the pipeline, defined in
[model.py](../src/oc_p05_attrition_ml_deployment/model.py):

- The numeric columns pass through unchanged.
- The travel frequency is encoded as an ordered number.
- Gender and overtime each become one binary column.
- Marital status, job title and field of study are one-hot encoded.

## Performance

At the alert threshold, on the test set (`test_metrics` in the metadata):

- Precision: 38%.
- Recall: 72%, with 34 of the 47 leavers found.
- PR-AUC: 0.52.

The alert threshold is about 0.25 (exact value under `threshold` in
[attrition_metadata.json](../models/attrition_metadata.json)). It was chosen in project 4, on the
training folds, for a minimum recall of 75%. The recall on the test set is below this minimum.

The test set also shows the limits of the cross-validation results:

- The model ties with the business rule: both have a precision of 38%, and the recall is 72%
  against 77% for the rule. The bootstrap intervals of both differences include zero.
- The PR-AUC drops from 0.65 in cross-validation to 0.52.

These figures come from the test set of project 4, not from production. The risk score is
[not a calibrated probability](api.md#endpoints).

## Versioning

`model_version` has the form `<version>-<hash>`:

- `<version>` is `model_version` in the metadata, set by `MODEL_VERSION` in
  [train_model.py](../scripts/train_model.py).
- `<hash>` is the first 8 characters of the SHA-256 of `models/attrition_pipeline.joblib`.

`/predict` returns it, and it is stored with each output in `model_outputs` (see the
[database schema](database.md#database-schema)).

Change `MODEL_VERSION` whenever the threshold or the hyperparameters change. The hash covers the
pipeline file only, so a new threshold alone would change the alerts under the same
`model_version`.

The metadata records under `versions` the versions of Python, scikit-learn, CatBoost, pandas and
NumPy used for the training. They are not checked when the API loads the model.

## Monitoring

[alert_rate.sql](../sql/alert_rate.sql) gives the predictions, the alerts and the alert rate per
day (UTC) and per model version. To run it, see
[Examples and queries](database.md#examples-and-queries).

To spot a drift, compare the alert rate of a model version over time. A lasting change calls for a
look at the inputs received: it can come from the model no longer fitting the employees, or only
from a change in who is sent to the API. A day with few predictions says little, and calls made
with the example script are counted like any other. The project defines no limit and sends no
notification.

## Retraining and release

Follow a regular schedule:

- Once a month, check the alert rate with [alert_rate.sql](../sql/alert_rate.sql).
- Once a year, retrain with the past year's data and the departures observed.

Retrain earlier when new labelled data arrives, the alert rate drifts or a library used by the
model is upgraded. A drift alone brings no new labels, so retraining on new data needs recent data
with outcomes. `model_inputs` holds no employee identifier, so the departures cannot be matched to
the logged inputs, and the yearly data with outcomes comes from HR.

[train_model.py](../scripts/train_model.py) reads `data/employees_cleaned.parquet` (or pass
`--data`), fits the pipeline, prints the test metrics and writes the pipeline and its metadata. It
uses the hyperparameters and the threshold written as constants in the script: it tunes nothing and
chooses no threshold.

### Rebuild the same model

To rebuild the model on the same data, for example after a library upgrade, run the script as it
is:

1. Upgrade the library, for example with `uv lock --upgrade-package catboost`, then run
   `uv sync`.
2. Train into a separate folder:

   ```bash
   uv run python scripts/train_model.py --output-dir data/candidate
   ```

3. Compare the new metadata, test metrics and library versions included, with the current one:

   ```bash
   diff models/attrition_metadata.json data/candidate/attrition_metadata.json
   ```

4. Copy the new files to the model folder:

   ```bash
   cp data/candidate/attrition_pipeline.joblib data/candidate/attrition_metadata.json models/
   ```

5. Run the [tests](../CONTRIBUTING.md#tests-and-coverage), then release.

The threshold and the hyperparameters are unchanged, so `MODEL_VERSION` can stay. The hash tells a
different pipeline file apart.

### Retrain on new data

New data needs the project 4 method again, outside this repository: tune the hyperparameters, then
choose the threshold for a minimum recall on the training folds. Then:

1. In `train_model.py`, set `MODEL_VERSION`, `CATBOOST_PARAMS` and `THRESHOLD` to their new
   values, and `EXPECTED_SPLIT` to the rows and leavers of the new training and test sets. The
   script stops when the split differs from `EXPECTED_SPLIT`, and its message gives the sizes it
   found.
2. Train into a separate folder:

   ```bash
   uv run python scripts/train_model.py --data <new data> --output-dir data/candidate
   ```

3. Compare the new test metrics with the current ones. The two test sets differ, so read small
   gaps with caution.
4. Copy the two files to `models/`, as in step 4 above.
5. Update the version expected by `test_predict_returns_score_alert_and_version` in
   `tests/test_api.py`. If the categories of a field changed, update `schemas.py` too.
6. Run the [tests](../CONTRIBUTING.md#tests-and-coverage), update the figures of this page, then
   release.

### Release and rollback

The model ships inside the image, so a new model reaches an environment only through a release:
merge the change into `main`, then follow [RELEASE.md](../RELEASE.md).

To roll back a model, [roll back the stack](../RELEASE.md#roll-back-a-stack) to the previous
release. The outputs already stored keep the `model_version` that produced them.

## Limits

- Production records no outcome: nothing tells whether an employee left, so the precision, the
  recall and the PR-AUC cannot be measured there.
- The alert rate is only a proxy. A stable rate does not show that the alerts are right.
- The training data is a fictional dataset, so the figures say nothing about real employees.
