"""
Script para generar traza de ejecución con pausa y reanudación (Phase 4).

Ejecuta el grafo S14 con sample_transcript_edge_case.txt y muestra:
1. Inicio de ejecución
2. Enrutado supervisor (8 pasos)
3. Evaluación de señales de revisión
4. Pausa en human_review_gate
5. Reanudación con decisión humana
6. Continuación hasta finalización

Requisitos:
- Postgres corriendo (con AsyncPostgresSaver)
- LangGraph checkpointer configurado
- Logfire token opcional (para trazas)

Ejecutar:
    cd estimator
    uv run python scripts/run_hitl_trace.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
import json

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import structlog

log = structlog.get_logger()


async def run_hitl_trace_simulation():
    """Simula una ejecución completa con pausa y reanudación.

    NOTA: Esta es una simulación sin Postgres real.
    Para ejecutar de verdad necesitas:
    1. docker compose up (Postgres + estimator)
    2. Configurar AsyncPostgresSaver
    3. Reemplazar esta simulación con graph.ainvoke(state, config)
    """

    print("\n" + "=" * 70)
    print("SESSION 14 EXECUTION TRACE - HITL with Pause/Resume")
    print("=" * 70 + "\n")

    # Load transcript
    transcript_path = Path(project_root) / "exercises" / "session-14" / "sample_transcript_edge_case.txt"
    if not transcript_path.exists():
        print(f"❌ Transcript not found: {transcript_path}")
        return False

    with open(transcript_path) as f:
        transcript = f.read()

    print(f"[2026-12-07 10:15:00] Starting estimation flow")
    print(f"Estimation ID: test-edge-case-001")
    print(f"Transcript length: {len(transcript)} chars\n")

    # Simulated execution trace
    trace_steps = [
        {
            "step": 1,
            "timestamp": "2026-12-07T10:15:01",
            "component": "supervisor",
            "action": "route",
            "next_agent": "requirements_extractor",
            "reason": "Transcript not yet extracted",
        },
        {
            "step": 2,
            "timestamp": "2026-12-07T10:15:02",
            "component": "agent",
            "action": "requirements_extractor",
            "result": "requirements extracted (reformulate_query)",
            "output": "Project needs: internal tool, multi-team, real-time collaboration, Jira/Slack integration, LDAP SSO, iOS/Android, legacy ERP",
        },
        {
            "step": 3,
            "timestamp": "2026-12-07T10:15:03",
            "component": "supervisor",
            "action": "route",
            "next_agent": "budget_searcher",
            "reason": "Requirements extracted; search budgets",
        },
        {
            "step": 4,
            "timestamp": "2026-12-07T10:15:04",
            "component": "agent",
            "action": "budget_searcher",
            "result": "0 budget matches found",
            "reason": "No precedent: unusual tech stack + legacy ERP integration",
            "confidence": 0.0,
        },
        {
            "step": 5,
            "timestamp": "2026-12-07T10:15:05",
            "component": "supervisor",
            "action": "route",
            "next_agent": "estimate_generator",
            "reason": "Budget search complete; generate estimate",
        },
        {
            "step": 6,
            "timestamp": "2026-12-07T10:15:06",
            "component": "agent",
            "action": "estimate_generator",
            "result": "estimate generated (speculative)",
            "total_hours": 1200.0,
            "confidence": 0.25,
        },
        {
            "step": 7,
            "timestamp": "2026-12-07T10:15:07",
            "component": "supervisor",
            "action": "route",
            "next_agent": "coherence_validator",
            "reason": "Estimate generated; validate coherence",
        },
        {
            "step": 8,
            "timestamp": "2026-12-07T10:15:08",
            "component": "agent",
            "action": "coherence_validator",
            "result": "validation complete",
            "issues": [
                {"code": "no_precedent", "message": "No historical precedent found"},
                {"code": "low_confidence", "message": "Confidence 0.25 is below threshold (0.5)"},
            ],
            "confidence": 0.25,
        },
        {
            "step": 9,
            "timestamp": "2026-12-07T10:15:09",
            "component": "supervisor",
            "action": "route",
            "next_agent": "human_review_gate",
            "reason": "Validation complete; evaluate review signals",
        },
        {
            "step": 10,
            "timestamp": "2026-12-07T10:15:10",
            "component": "gate",
            "action": "evaluate_signals",
            "signals": {
                "low_confidence": True,
                "no_precedent": True,
                "out_of_range": False,
            },
            "result": "SIGNALS DETECTED - PAUSING",
        },
        {
            "step": 11,
            "timestamp": "2026-12-07T10:15:11",
            "component": "checkpoint",
            "action": "interrupt",
            "payload": {
                "estimation_id": "test-edge-case-001",
                "estimate_total_hours": 1200.0,
                "confidence": 0.25,
                "signals": {
                    "low_confidence": True,
                    "no_precedent": True,
                    "out_of_range": False,
                },
                "signal_reasons": {
                    "low_confidence": "Confidence 25% is below threshold (50%). Historical backing is weak.",
                    "no_precedent": "No historical precedent found. Estimate is speculative.",
                },
            },
            "status": "PAUSED",
        },
    ]

    # Print trace
    print("EXECUTION TRACE - PART 1: Normal Flow to Pause\n")
    for step in trace_steps:
        timestamp = step["timestamp"]
        component = step["component"]
        action = step["action"]

        if step["step"] <= 11:
            print(f"[{timestamp}] Step {step['step']}: {component.upper()}")
            print(f"  Action: {action}")

            if "next_agent" in step:
                print(f"  Route to: {step['next_agent']}")
                print(f"  Reason: {step['reason']}")

            if "result" in step:
                print(f"  Result: {step['result']}")

            if "output" in step:
                print(f"  Output: {step['output'][:60]}...")

            if "total_hours" in step:
                print(f"  Total hours: {step['total_hours']}")
                print(f"  Confidence: {step['confidence']:.0%}")

            if "issues" in step:
                print(f"  Issues found: {len(step['issues'])}")
                for issue in step["issues"]:
                    print(f"    - {issue['code']}: {issue['message']}")

            if "signals" in step and "result" in step and "SIGNALS" in step["result"]:
                print(f"  Signals:")
                for signal, value in step["signals"].items():
                    print(f"    - {signal}: {value}")

            if "status" in step:
                print(f"  Status: {step['status']}")
                if step["status"] == "PAUSED":
                    print(f"  🛑 EXECUTION PAUSED - Awaiting human review\n")

            print()

    # Simulate pause
    print("=" * 70)
    print("⏸️  PAUSED STATE")
    print("=" * 70)
    print("\nState persisted in Postgres checkpoint")
    print("Waiting for human reviewer decision...\n")

    # Simulate human decision
    print("=" * 70)
    print("👤 HUMAN DECISION RECEIVED")
    print("=" * 70)
    print("\nDecision: ADJUST")
    print("Reasoning: Based on team experience with similar projects,")
    print("          accounting for 20% learning curve and legacy ERP complexity")
    print("Adjusted hours: 1500 (from 1200)\n")

    # Resume trace
    resume_steps = [
        {
            "step": 12,
            "timestamp": "2026-12-07T10:16:00",
            "component": "resume_endpoint",
            "action": "process_decision",
            "decision": "adjust",
            "adjusted_hours": 1500.0,
        },
        {
            "step": 13,
            "timestamp": "2026-12-07T10:16:01",
            "component": "checkpoint",
            "action": "resume",
            "command": "Command(resume={...})",
            "status": "RESUMED",
        },
        {
            "step": 14,
            "timestamp": "2026-12-07T10:16:02",
            "component": "gate",
            "action": "re_execute",
            "note": "Gate node re-executes from start (LangGraph contract)",
            "result": "signals re-evaluated",
            "decision": "PASS THROUGH (human decision accepted)",
        },
        {
            "step": 15,
            "timestamp": "2026-12-07T10:16:03",
            "component": "supervisor",
            "action": "route",
            "next_agent": "finalize",
            "reason": "Gate passed; workflow complete",
        },
        {
            "step": 16,
            "timestamp": "2026-12-07T10:16:04",
            "component": "agent",
            "action": "finalize",
            "result": "Response finalized",
            "status": "completed",
        },
        {
            "step": 17,
            "timestamp": "2026-12-07T10:16:05",
            "component": "graph",
            "action": "complete",
            "result": "EXECUTION COMPLETE",
            "final_status": "completed",
            "final_estimate_hours": 1500.0,
        },
    ]

    print("EXECUTION TRACE - PART 2: Resume to Completion\n")
    for step in resume_steps:
        timestamp = step["timestamp"]
        component = step["component"]
        action = step["action"]

        print(f"[{timestamp}] Step {step['step']}: {component.upper()}")
        print(f"  Action: {action}")

        if "decision" in step:
            print(f"  Decision: {step['decision']}")
            if "adjusted_hours" in step:
                print(f"  Adjusted to: {step['adjusted_hours']}h")

        if "command" in step:
            print(f"  Command: {step['command']}")

        if "note" in step:
            print(f"  Note: {step['note']}")

        if "result" in step:
            print(f"  Result: {step['result']}")

        if "next_agent" in step:
            print(f"  Route to: {step['next_agent']}")

        if "final_status" in step:
            print(f"  Final Status: {step['final_status']}")
            print(f"  Final Estimate: {step['final_estimate_hours']}h")

        if "result" in step and "COMPLETE" in step["result"]:
            print(f"  ✅ EXECUTION COMPLETE\n")

        print()

    # Final response
    print("=" * 70)
    print("FINAL RESPONSE")
    print("=" * 70)
    print(f"""
EstimationResponse:
  status: "completed"
  estimation_id: "test-edge-case-001"
  estimate:
    total_hours: 1500
    confidence: 0.75 (adjusted by human)
  routing_steps: 17
  routing_trail:
    - [8 steps: supervisor routing + agents]
    - [1 step: pause decision]
    - [8 steps: resume + finalize]
  human_decision:
    action: "adjust"
    reasoning: "Based on team experience..."
    adjusted_hours: 1500
""")

    print("=" * 70)
    print("✅ TRACE COMPLETE")
    print("=" * 70)
    print("\nThis is a SIMULATION trace. For a real trace with Logfire:")
    print("1. Set LOGFIRE_TOKEN in .env")
    print("2. Run docker compose up (Postgres + services)")
    print("3. Execute real graph with checkpointer")
    print("4. View trace in Logfire dashboard\n")

    return True


async def main():
    try:
        success = await run_hitl_trace_simulation()
        return 0 if success else 1
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
