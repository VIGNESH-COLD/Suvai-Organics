import asyncio
import sys
from google.antigravity import Agent, LocalAgentConfig, CapabilitiesConfig


async def run_agent(agent: Agent, prompt: str, label: str) -> str:
    print(f"\n=== {label} ===")
    response = await agent.chat(prompt)
    chunks = []
    async for token in response:
        sys.stdout.write(token)
        sys.stdout.flush()
        chunks.append(token)
    print()
    return "".join(chunks)


async def main():
    # Agent 1: Deep Bug Checker (read-only for safety)
    checker_cfg = LocalAgentConfig(
        system_instructions=(
            "You are a senior debugging and security engineer. "
            "Deeply inspect the codebase for runtime errors, logic bugs, edge cases, "
            "race conditions, and unhandled exceptions. "
            "For each bug, list the exact file path, line numbers, root cause, and suggested fix."
        )
    )

    # Agent 2: Bug Fixer (write/command tools enabled)
    fixer_cfg = LocalAgentConfig(
        system_instructions=(
            "You are a senior software engineer. "
            "Fix every bug listed in the report cleanly without breaking existing behavior, "
            "and run the project's tests or linter to verify your fixes."
        ),
        capabilities=CapabilitiesConfig(),
    )

    target = input("Enter file or folder to check (or press Enter for entire repo): ").strip()
    scope = f"in `{target}`" if target else "across the repository"

    async with Agent(checker_cfg) as checker, Agent(fixer_cfg) as fixer:
        # Step 1: Deeply check for errors and bugs
        bug_report = await run_agent(
            checker,
            f"Deeply analyze the code {scope} and report all errors and bugs.",
            "BUG CHECKER",
        )

        # Step 2: Fix the reported bugs
        await run_agent(
            fixer,
            f"Fix all the bugs found in this report and verify the fixes:\n\n{bug_report}",
            "BUG FIXER",
        )


if __name__ == "__main__":
    asyncio.run(main())