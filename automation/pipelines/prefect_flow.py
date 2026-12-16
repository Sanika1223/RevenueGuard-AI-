import json

from prefect import flow, task
from prefect.cache_policies import NO_CACHE
from automation.pipelines.run import run_once


@task(cache_policy=NO_CACHE, log_prints=True)
def pipeline_task():
    result = run_once()

    print(json.dumps(result, indent=2, default=str))

    if result["status"] != "Success":
        raise RuntimeError(str(result["errors"]))

    if result["outbox"]["failed_or_uncertain"] > 0:
        raise RuntimeError("Email delivery requires review")

    return result


@flow(
    name="RevenueGuard financial reconciliation",
    log_prints=True
)
def revenueguard_flow():
    return pipeline_task()


if __name__ == "__main__":
    revenueguard_flow.serve(
        name="financial-monitoring",
        interval=30,
        limit=1,
        global_limit=1
    )