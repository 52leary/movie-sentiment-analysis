from datetime import datetime


def jobs_payload() -> dict:
    return {
        "total_unprocessed": 7210,
        "total_processed": 38000,
        "worker_status": "idle",
    }


def analyze_payload() -> dict:
    timestamp = int(datetime.utcnow().timestamp())
    return {
        "job_id": f"mock-nlp-job-{timestamp}",
        "status": "dispatched",
    }
