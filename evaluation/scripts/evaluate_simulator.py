import argparse
import json
import time
import statistics
from pathlib import Path
from datetime import datetime, timezone

from backend.app.llm.simulator import CustomerSimulator
from backend.app.llm.fallback_service import FallbackLLMService


class LiveOnlyService(FallbackLLMService):

    def _invoke_with_fallback(self, run_provider_fn, mock_fn):
        return run_provider_fn("groq")


parser = argparse.ArgumentParser()
parser.add_argument("--limit", type=int, default=12)
parser.add_argument("--delay", type=float, default=10)
args = parser.parse_args()

service = LiveOnlyService(providers=["groq"])
simulator = CustomerSimulator(llm_service=service)

with open("evaluation/datasets/simulator_scenarios.json") as f:
    scenarios = json.load(f)

with open("evaluation/datasets/employee_responses.json") as f:
    employee_responses = json.load(f)

run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

output_path = Path(
    f"evaluation/results/simulator_multiturn_{run_id}.jsonl"
)

output_path.parent.mkdir(parents=True, exist_ok=True)

results = []
conversation_count = 0

for scenario in scenarios:

    for persona in scenario["personas"]:

        for strategy in ["helpful", "dismissive"]:

            if conversation_count >= args.limit:
                break

            scenario_id = scenario["scenario_id"]

            conversation_id = (
                f"{scenario_id}-{persona}-{strategy}"
            )

            session = {
                "session_id": conversation_id,
                "interaction_mode": "simulator",
                "product_name": scenario["product_name"],
                "product_context": scenario["product_context"],
                "customer_scenario": scenario["customer_scenario"],
                "persona": persona,
                "emotional_progression": "stable",
                "status": "active"
            }

            history = []
            conversation_count += 1

            print("\n" + "=" * 60)
            print("Conversation:", conversation_id)

            for turn in range(1, 9):

                employee_reply = ""

                if turn > 1:

                    employee_reply = employee_responses[
                        scenario_id
                    ][strategy][turn - 2]

                    history.append({
                        "sender": "employee",
                        "message_text": employee_reply
                    })

                start = time.perf_counter()

                try:
                    customer_reply = simulator.generate_reply(
                        session=session,
                        messages=history
                    )

                    if not customer_reply.strip():
                        raise ValueError("Empty customer reply")

                    status = "PASS"
                    error = ""

                except Exception as exc:

                    customer_reply = ""
                    status = "ERROR"
                    error = type(exc).__name__

                latency = time.perf_counter() - start

                record = {
                    "run_id": run_id,
                    "conversation_id": conversation_id,
                    "scenario_id": scenario_id,
                    "scenario": scenario["customer_scenario"],
                    "persona": persona,
                    "strategy": strategy,
                    "emotional_progression": "stable",
                    "customer_turn": turn,
                    "employee_reply": employee_reply,
                    "customer_reply": customer_reply,
                    "model": service.model_names["groq"],
                    "provider": "groq",
                    "latency_seconds": round(latency, 3),
                    "status": status,
                    "error": error
                }

                results.append(record)

                with output_path.open("a", encoding="utf-8") as f:
                    f.write(
                        json.dumps(record, ensure_ascii=False) + "\n"
                    )

                print(f"\nTurn {turn}")

                if employee_reply:
                    print("Employee:", employee_reply)

                print("Customer:", customer_reply)
                print("Latency:", round(latency, 3), "seconds")
                print("Status:", status)

                if status == "ERROR":
                    print("Error:", error)
                    print("Stopping this conversation.")
                    time.sleep(args.delay)
                    break

                history.append({
                    "sender": "customer",
                    "message_text": customer_reply
                })

                time.sleep(args.delay)


successful = [
    r for r in results if r["status"] == "PASS"
]

latencies = [
    r["latency_seconds"] for r in successful
]

print("\n" + "=" * 60)
print("MULTI-TURN EVALUATION SUMMARY")
print("Conversations attempted:", conversation_count)
print("Planned customer turns:", conversation_count * 8)
print("Attempted customer turns:", len(results))
print("Successful generations:", len(successful))
print("Errors:", len(results) - len(successful))
print("Unattempted turns:", conversation_count * 8 - len(results))

if results:
    print(
        "Generation success rate:",
        round(len(successful) / len(results) * 100, 2),
        "%"
    )

if latencies:
    print(
        "Mean latency:",
        round(statistics.mean(latencies), 3),
        "seconds"
    )

    print(
        "Median latency:",
        round(statistics.median(latencies), 3),
        "seconds"
    )

    print("Maximum latency:", max(latencies), "seconds")

print("Results saved to:", output_path)
