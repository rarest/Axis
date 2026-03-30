"""
Axis POC - End-to-End Demo Script (with Planner Integration)

Flow:
User Input -> Intent Understanding -> Memory Query -> Planner 
         -> Skill Execution -> Output

Supports:
1. Live Mode: Actual MiniMax LLM + Tavily calls
2. Demo Mode: Simulated intent parsing
"""

import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax

load_dotenv()


def print_intent(intent):
    """Print intent analysis results"""
    console = Console()
    
    table = Table(title="Intent Analysis")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="green")
    
    table.add_row("Type", intent.intent_type)
    table.add_row("Action", intent.action)
    table.add_row("Confidence", f"{intent.confidence:.2f}")
    table.add_row("Reasoning", intent.reasoning[:100] if intent.reasoning else "")
    
    if intent.entities:
        table.add_row("Entities", str(intent.entities)[:200])
    if intent.constraints:
        table.add_row("Constraints", str(intent.constraints)[:200])
    
    console.print(table)


def print_plan(plan):
    """Print task plan"""
    console = Console()
    
    table = Table(title=f"Task Plan ({len(plan.steps)} steps)")
    table.add_column("Step", style="cyan", width=4)
    table.add_column("Description", style="white")
    table.add_column("Skill", style="yellow")
    table.add_column("Depends", style="dim", width=10)
    
    for step in plan.steps:
        deps = str(step.depends_on) if step.depends_on else "-"
        table.add_row(
            str(step.id),
            step.description[:50],
            step.skill_name,
            deps
        )
    
    console.print(table)


def print_execution_result(name, result):
    """Print execution result"""
    console = Console()
    
    if result.success:
        console.print(f"[green]  [{name}] Success[/green]")
        if isinstance(result.output, dict):
            # 只打印关键字段，避免 Unicode 问题
            if "answer" in result.output:
                answer = result.output["answer"]
                if answer:
                    console.print(f"    [bold]AI Summary:[/bold]")
                    console.print(f"    {str(answer)[:500]}")
            if "results" in result.output and result.output["results"]:
                results = result.output["results"]
                console.print(f"    [bold]Top {min(3, len(results))} Results:[/bold]")
                for i, r in enumerate(results[:3], 1):
                    title = r.get("title", "N/A")[:60] if isinstance(r, dict) else "N/A"
                    url = r.get("url", "")[:80] if isinstance(r, dict) else ""
                    console.print(f"    {i}. {title}")
                    if url:
                        console.print(f"       {url}")
    else:
        console.print(f"[red]  [{name}] Failed: {result.error}[/red]")


async def run_live_mode(user_input: str, intent_engine, memory_store, 
                        skill_registry, planner=None):
    """Live mode: Call APIs"""
    console = Console()
    
    # Step 1: Intent Understanding
    console.print("\n[bold cyan]-> Step 1: Intent Understanding[/bold cyan]")
    try:
        intent = intent_engine.parse(user_input)
        print_intent(intent)
    except Exception as e:
        console.print(f"[red]Intent parsing failed: {e}[/red]")
        return
    
    # Step 2: Memory Query
    console.print("\n[bold cyan]-> Step 2: Memory Query[/bold cyan]")
    context = memory_store.get_context(user_input)
    if context:
        console.print(f"[green]Found:[/green]\n{context}")
    else:
        console.print("[dim]No relevant memory[/dim]")
    
    # Step 3: Task Planning (for complex intents)
    if len(intent.entities) > 2 or intent.intent_type in ["schedule", "general"]:
        console.print("\n[bold cyan]-> Step 3: Task Planning[/bold cyan]")
        if planner:
            try:
                plan = planner.plan(user_input, context)
                print_plan(plan)
                
                # Step 4: Execute Plan
                console.print("\n[bold cyan]-> Step 4: Execute Plan[/bold cyan]")
                exec_result = await planner.execute_plan(plan, skill_registry, memory_store)
                
                if exec_result["success"]:
                    console.print(f"[green]Plan completed successfully[/green]")
                else:
                    console.print(f"[yellow]Plan partially completed: {exec_result['completed']}/{exec_result['total']}[/yellow]")
                
                # Print step results
                for step_result in exec_result.get("steps", []):
                    if step_result.get("success"):
                        console.print(f"  [green]Step {step_result['id']}: OK[/green]")
                        # If this is a web_search step, print the results
                        if step_result.get("output"):
                            output = step_result["output"]
                            if isinstance(output, dict):
                                if output.get("response"):
                                    # General conversation response
                                    console.print(f"\n[bold green]Euler:[/bold green]")
                                    console.print(output["response"][:500])
                                elif output.get("answer"):
                                    console.print(f"\n[bold green]AI Summary:[/bold green]")
                                    console.print(output["answer"][:300])
                                if output.get("results"):
                                    console.print(f"\n[bold green]Results ({len(output['results'])}):[/bold green]")
                                    for i, r in enumerate(output["results"][:5], 1):
                                        console.print(f"  {i}. {r.get('title', 'N/A')}")
                                        console.print(f"     {r.get('url', '')}")
                    else:
                        console.print(f"  [red]Step {step_result['id']}: {step_result.get('error', 'failed')}[/red]")
                
                # If no steps were executed and this is a general intent, fall back to general conversation
                if exec_result.get("total", 0) == 0 and intent.intent_type == "general":
                    console.print("\n[bold cyan]-> Fallback: General Conversation[/bold cyan]")
                    gc_skill = skill_registry.get("general_conversation")
                    if gc_skill:
                        result = await skill_registry.execute("general_conversation", {"message": user_input}, memory_store)
                        if result.success and isinstance(result.output, dict) and result.output.get("response"):
                            console.print(f"\n[bold green]Euler:[/bold green]")
                            console.print(result.output["response"][:500])
                        elif not result.success:
                            console.print(f"[yellow]General conversation: {result.error}[/yellow]")
                
                return
            except Exception as e:
                console.print(f"[yellow]Planning failed, falling back: {e}[/yellow]")
        
        # Fallback to direct skill execution
        console.print("\n[bold cyan]-> Step 3-4: Direct Skill Execution[/bold cyan]")
    else:
        console.print("\n[bold cyan]-> Step 3: Skill Routing & Execution[/bold cyan]")
    
    # Direct skill execution for simple intents
    skill = skill_registry.find_by_intent(intent.intent_type, intent.action)
    
    if skill:
        console.print(f"[green]Skill: {skill.name}[/green]")
        
        # Build params from intent
        params = intent.entities.copy()
        
        # Fix common parameter name mismatches
        if "topic" in params and "query" not in params:
            params["query"] = params.pop("topic")
        
        # Special handling for different skill types
        if skill.name == "web_search":
            result = await skill_registry.execute(skill.name, params, memory_store)
            print_execution_result("web_search", result)
            
            if result.success and isinstance(result.output, dict):
                if result.output.get("answer"):
                    console.print(f"\n[bold green]AI Summary:[/bold green]")
                    console.print(result.output["answer"])
                if result.output.get("results"):
                    console.print(f"\n[bold green]Results ({len(result.output['results'])}):[/bold green]")
                    for i, r in enumerate(result.output["results"][:5], 1):
                        console.print(f"  {i}. {r.get('title', 'N/A')}")
                        console.print(f"     {r.get('url', '')}")
        
        elif skill.name == "code_executor":
            # Generate and execute code
            code = generate_code_from_intent(intent)
            if code:
                params["code"] = code
                result = await skill_registry.execute(skill.name, params, memory_store)
                print_execution_result("code_executor", result)
                
                if result.success:
                    console.print(f"\n[bold green]Output:[/bold green]")
                    syntax = Syntax(result.output.get("output", ""), "python", theme="monokai")
                    console.print(syntax)
            else:
                console.print("[yellow]Could not generate code[/yellow]")
        
        elif skill.name == "memory":
            # Auto-save important info to memory
            if intent.action in ["save_preference", "remember"]:
                params["operation"] = "add"
                params["category"] = "personal"
            else:
                params["operation"] = "search"
            
            result = await skill_registry.execute(skill.name, params, memory_store)
            print_execution_result("memory", result)
        
        elif skill.name == "calendar":
            params.setdefault("operation", "list")
            result = await skill_registry.execute(skill.name, params, memory_store)
            print_execution_result("calendar", result)
        
        elif skill.name == "email":
            if intent.action == "send_email":
                params["operation"] = "send"
            result = await skill_registry.execute(skill.name, params, memory_store)
            print_execution_result("email", result)
        
        else:
            result = await skill_registry.execute(skill.name, params, memory_store)
            print_execution_result(skill.name, result)
    
    else:
        console.print("[dim]No matching skill, using general handling[/dim]")
        console.print(f"[dim]Intent: {intent.intent_type} / {intent.action}[/dim]")


def generate_code_from_intent(intent) -> str:
    """Generate code from intent (simple version)"""
    if intent.action == "write_code":
        language = intent.entities.get("language", "python").lower()
        algorithm = intent.entities.get("algorithm", "")
        
        if language == "python":
            if "sort" in algorithm.lower() or "quicksort" in algorithm.lower():
                return '''def quicksort(arr):
    """Quick sort implementation"""
    if len(arr) <= 1:
        return arr
    pivot = arr[len(arr) // 2]
    left = [x for x in arr if x < pivot]
    middle = [x for x in arr if x == pivot]
    right = [x for x in arr if x > pivot]
    return quicksort(left) + middle + quicksort(right)

# Test
print("QuickSort Test:")
test_arr = [3, 6, 8, 10, 1, 2, 1]
print(f"Original: {test_arr}")
print(f"Sorted:   {quicksort(test_arr.copy())}")'''
    
    return ""


def main():
    console = Console()
    
    # Load environment
    load_dotenv()
    
    # Check API keys
    minimax_key = os.getenv("MINIMAX_API_KEY")
    tavily_key = os.getenv("TAVILY_API_KEY")
    is_live_mode = bool(minimax_key)
    
    if is_live_mode:
        console.print(Panel(
            f"[bold green]Axis POC - Live Mode[/bold green]\n"
            f"MiniMax: {minimax_key[:15]}...\n"
            f"Tavily: {'Configured' if tavily_key else 'Not configured'}",
            title="Axis AI Middleware",
            subtitle="Type 'quit' to exit"
        ))
    else:
        console.print(Panel(
            "[yellow]Running in DEMO Mode[/yellow]",
            title="Axis AI Middleware",
            subtitle="Configure API keys in .env for live mode"
        ))
    
    # Initialize components
    from src.core.intent.intent_engine import IntentEngine
    from src.core.memory import MemoryStore
    from src.core.skill import SkillRegistry
    from src.core.planner import TaskPlanner
    
    intent_engine = None
    planner = None
    skill_registry = SkillRegistry()
    memory_store = MemoryStore(storage_path="./data/memory")
    
    if is_live_mode:
        try:
            intent_engine = IntentEngine(model="MiniMax-M2.7", provider="minimax")
            planner = TaskPlanner(model="MiniMax-M2.7", provider="minimax")
            console.print("[green]All components initialized[/green]")
        except Exception as e:
            console.print(f"[red]Init failed: {e}[/red]")
            is_live_mode = False
    
    # Initialize sample memory
    if not memory_store.get_recent(limit=1):
        memory_store.add(
            "User is working on AI-OS project, interested in AGI and intelligent agents",
            "project",
            ["AI-OS", "AGI"]
        )
    
    # Example queries
    console.print("\n[dim]Example queries:[/dim]")
    examples = [
        "Search AI hot news today",
        "Write Python quicksort code",
        "Remember I like coffee",
        "Show my calendar for today",
        "Check my emails",
        "Search for papers about world models",
    ]
    for i, ex in enumerate(examples, 1):
        console.print(f"  {i}. {ex}")
    
    # Main loop
    while True:
        console.print("\n" + "=" * 60)
        user_input = input("> ").strip()
        
        if user_input.lower() in ["quit", "q", "exit"]:
            break
        
        if not user_input:
            continue
        
        console.print(f"\n[dim]Input: {user_input}[/dim]")
        
        if is_live_mode:
            import asyncio
            asyncio.run(run_live_mode(
                user_input, intent_engine, memory_store, skill_registry, planner
            ))
        else:
            console.print("[yellow]Demo mode - configure API keys for full functionality[/yellow]")
        
        console.print("\n" + "-" * 60)


if __name__ == "__main__":
    main()
