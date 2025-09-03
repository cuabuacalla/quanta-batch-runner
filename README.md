# Quanta Batch Runner

Command-line tool to orchestrate batch runs in Quanta using Domino Flows.

### Current usage and options
```shell
usage: batch [-h] [--subset SUBSET [SUBSET ...]] [--log-level {INFO,DEBUG}] [--config CONFIG] [--level {stage,prod}]

Execute batch run using Domino Flows

options:
  -h, --help            show this help message and exit
  --subset SUBSET [SUBSET ...]
                        Optional subset of deliverables to run.
                        Can be passed as a single comma-separated string or multiple space-delimited strings.
                        Omit to run all deliverables specified in the config file (default: ())
  --log-level {INFO,DEBUG}
                        Set the logging level for the runner script.
                        NOTE: This does NOT affect the log level of the workflow jobs themselves (default: INFO)
  --config CONFIG       Path to the configuration file to use for the batch run (default: /mnt/code/batch.json)
  --level {stage,prod}  The execution level of the batch run (default: stage)

EXAMPLES:

Execute a full staging run:
    batch

Execute a subset of deliverables in staging:
    batch --subset ADAM.ADLB ADAM.ADLBHY
    batch --subset ADAM.ADLB,ADAM.ADLBHY

Execute a production run:
    batch --level prod

Execute a run using a different config file:
    batch --config /path/to/config.json

Enable debug logging for the runner script:
    batch --log-level DEBUG
```

## Development Setup

1. Install [`PDM`](https://pdm-project.org)
2. Clone repo
3. Configure venv
   - If developing inside a Domino workspace: `pip3 install -e . && pip3 install --group test .`
    - Ensure you're using the `/opt/conda/bin/python` interpreter as that is the venv where the Domino Flyte plugins are installed
    - Despite specifing an editable install with `-e` you may still need to re-run `pip install -e`  after making code changes due to some weird behavior observed
   - If developing locally: `pdm install`
     - The Domino Flyte plugins require some additional steps outside of a workspace, inquire for details
4. `pdm run $SHELL` to activate a venv shell
5. Script can be run as `batch` within the venv or externally using `pdm run batch`
  - See `batch --help` for usage details
  - Tests can be run with `pdm run test`
    - Coverage report will be in `htmlcov` folder

### Dependencies
The program itself has no runtime dependencies beyond the Python standard library, Domino client, and Flyte libraries (including the Domino Flyte plugins). All of the runtime dependencies are present in the Domino Standard Environment image, so no additional installation or setup is required to use the tool within Domino.

### Running in Domino
#### In a workspace
`/mnt/imported/code/quanta-batch-runner/batch` or `cd` to `/mnt/imported/code/quanta-batch-runner` then run `./batch`

#### As a Domino job
In the file dropdown, select the `quanta-batch-runner` repo, then type/select `batch`

Note that the runner Domino job will exit after submitting the workflow.


In all cases, the URL to the Flyte console (*not* the Flows UI within Domino) will be printed at the end like `pyflyte run`.