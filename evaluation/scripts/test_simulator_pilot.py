import json
import time
from pathlib import Path

from backend.app.llm.simulator import CustomerSimulator
from backend.app.llm.fallback_service import FallbackLLMService


class LiveOnlyService(FallbackLLMService):

    def _invoke_with_fallback(self, run_provider_fn, mock_fn):
        return run_provider_fn("groq")


service = LiveOnlyService(providers=["groq"])
simulator = CustomerSimulator(llm_service=service)

dataset_path = Path(
    "evaluation/datasets/simulator_scenarios.json"
)

with dataset_path.open() as f:
    scenarios = json.load(f)

results = []

for scenario in scenarios:

    for persona in scenario["personas"]:

        session = {
            "session_id": f"{scenario['scenario_id']}-{persona}",
            "interaction_mode": "simulator",
            "product_name": scenario["product_name"],
            "product_context": scenario["product_context"],
            "customer_scenario": scenario["customer_scenario"],
            "persona": persona,
            "emotional_progression": "stable",
            "status": "active"
        }

        start = time.perf_counter()

        try:
            reply = simulator.generate_reply(
                session=session,
                messages=[]
            )

            status = "PASS" if reply.strip() else "FAIL"
            error = ""

        except Exception as exc:
            reply = ""
            status = "ERROR"
            error = type(exc).__name__

        latency = time.perf_counter() - start

        result = {
            "scenario_id": scenario["scenario_id"],
            "scenario": scenario["customer_scenario"],
            "persona": persona,
            "model": service.model_names["groq"],
            "provider": "groq",
            "customer_reply": reply,
            "latency_seconds": round(latency, 3),
            "status": status,
            "error": error
        }

        results.append(result)

        print("-" * 60)
        print("Scenario:", scenario["scenario_id"])
        print("Persona:", persona)
        print("Response:", reply)
        print("Latency:", round(latency, 3), "seconds")
        print("Status:", status)

        time.sleep(3)

output_path = Path(
    "evaluation/results/simulator_pilot_results.json"
)

with output_path.open("w") as f:
    json.dump(results, f, indent=4)

passed = sum(r["status"] == "PASS" for r in results)

print("\nPILOT TEST SUMMARY")
print("Total tests:", len(results))
print("Successful generations:", passed)
print("Failed or blocked tests:", len(results) - passed)
print("Results saved to:", output_path)
