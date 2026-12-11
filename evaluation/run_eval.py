"""Score the deployed chatbot on evaluation/questions.yml and log the run to MLflow.

Run by CI after each deploy from main, and by hand the same way:
    python evaluation/run_eval.py <schema> --experiment-id <id>

Each question goes to the chatbot's POST /responses, as a user would ask it. MLflow's
mlflow.genai.evaluate traces every call and records two scorers per answer (facts and
sources, rules in evaluation/scoring.py) in the experiment's Evaluations tab. The run also
gets summary metrics and a results table.

Exit code 1 if any of the brief's 13 questions is still wrong after one retry; the other
questions are reported but never fail CI (docs/project-plan.md, "When the evaluation runs").
A brief question that passes only on the retry is reported as flaky.
"""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scoring import check_facts, check_sources, load_questions, score  # noqa: E402

TIMEOUT_S = 240


def answer_text(response: dict) -> str:
    """The assistant's final message text from a Responses API response."""
    messages = [item for item in response.get("output", []) if item.get("type") == "message"]
    if not messages:
        return ""
    return "\n".join(c.get("text", "") for c in messages[-1].get("content", []) if c.get("type") == "output_text")


def make_asker(workspace, schema: str):
    url = workspace.apps.get(f"chat-{schema}").url.rstrip("/") + "/responses"

    def ask(question: str) -> str:
        headers = {**workspace.config.authenticate(), "Content-Type": "application/json"}
        body = json.dumps({"input": [{"role": "user", "content": question}]}).encode()
        error = None
        # A dropped connection says nothing about the answer, so it gets one more try. An error
        # after that is scored as a wrong answer rather than crashing the run.
        for _ in range(2):
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                    return answer_text(json.load(response))
            except Exception as e:  # noqa: BLE001
                error = e
        return f"ERROR: {error}"
    return ask


def mlflow_scorers():
    from mlflow.entities import Feedback
    from mlflow.genai.scorers import scorer

    @scorer
    def facts(outputs, expectations) -> Feedback:
        ok, why = check_facts(outputs, expectations)
        return Feedback(value=ok, rationale=why)

    @scorer
    def sources(outputs, expectations) -> Feedback:
        ok, why = check_sources(outputs, expectations)
        return Feedback(value=ok, rationale=why)

    return [facts, sources]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("schema")
    parser.add_argument("--experiment-id", default=os.environ.get("LARKMOOR_EVAL_EXPERIMENT_ID"))
    args = parser.parse_args()

    import mlflow
    from databricks.sdk import WorkspaceClient

    workspace = WorkspaceClient()
    ask = make_asker(workspace, args.schema)
    questions = load_questions()
    by_question = {q["question"]: q for q in questions}
    answers: dict[str, str] = {}

    def predict(question: str) -> str:
        answers[question] = ask(question)
        return answers[question]

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "databricks"))
    if args.experiment_id:
        mlflow.set_experiment(experiment_id=args.experiment_id)
    # Four at a time: like a few people using the chat page at once.
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "4")

    data = [{"inputs": {"question": q["question"]},
             "expectations": {k: q[k] for k in ("id", "kind", "facts", "sources") if k in q}}
            for q in questions]
    commit = os.environ.get("CI_COMMIT_SHORT_SHA", "local")
    with mlflow.start_run(run_name=f"eval {commit}") as run:
        mlflow.genai.evaluate(data=data, predict_fn=predict, scorers=mlflow_scorers())

        rows, flaky = [], []
        for q in questions:
            answer = answers.get(q["question"], "")
            result = score(answer, q)
            if q.get("brief") and not result["correct"]:
                retry = ask(q["question"])
                if score(retry, q)["correct"]:
                    flaky.append(q["id"])
                    answer, result = retry, score(retry, q)
            rows.append({"id": q["id"], "kind": q["kind"], "brief": bool(q.get("brief")),
                         "correct": result["correct"], "facts": result["facts_why"],
                         "sources": result["sources_why"], "answer": answer})

        brief = [r for r in rows if r["brief"]]
        metrics = {
            "brief_correct": sum(r["correct"] for r in brief),
            "brief_total": len(brief),
            "all_correct": sum(r["correct"] for r in rows),
            "all_total": len(rows),
            "brief_flaky": len(flaky),
        }
        for kind in ("document", "table", "combined", "decline"):
            of_kind = [r for r in rows if r["kind"] == kind]
            metrics[f"{kind}_correct_pct"] = round(100 * sum(r["correct"] for r in of_kind) / len(of_kind), 1)
        mlflow.log_metrics(metrics)
        mlflow.log_table({k: [r[k] for r in rows] for k in rows[0]}, artifact_file="results.json")
        mlflow.set_tags({"commit": commit, "flaky_brief_questions": ",".join(flaky) or "none"})

    for r in rows:
        mark = "PASS" if r["correct"] else "FAIL"
        note = " (passed on retry)" if r["id"] in flaky else ""
        print(f"{mark} {r['id']:4} {'brief' if r['brief'] else '     '} {r['kind']:9} {r['facts']} | {r['sources']}{note}")
    print(f"\nBrief: {metrics['brief_correct']}/{metrics['brief_total']}  All: "
          f"{metrics['all_correct']}/{metrics['all_total']}  Flaky: {', '.join(flaky) or 'none'}")
    print(f"MLflow run: {run.info.run_id}")
    wrong = [r["id"] for r in brief if not r["correct"]]
    if wrong:
        print(f"FAIL: brief questions answered wrongly: {', '.join(wrong)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
