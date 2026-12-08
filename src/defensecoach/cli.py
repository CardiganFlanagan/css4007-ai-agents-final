import argparse
import sys

from .agent import Agent, InputError
from .config import ConfigError, load_settings
from .llm_client import LLMError, make_client
from .tools import Repo, ToolError


def main(argv=None):
    parser = argparse.ArgumentParser(prog="defensecoach", description="Practice for the defense of your project")
    parser.add_argument("--repo", required=True, help="path to the project you want to be examined on")
    parser.add_argument("-v", "--verbose", action="store_true", help="show every tool call")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        repo = Repo(args.repo)
    except (ConfigError, ToolError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    agent = Agent(make_client(settings), repo, verbose=args.verbose)
    print(f"DefenseCoach on {repo.root.name} ({settings.provider}: {settings.model}). Type 'exit' to finish.")

    while True:
        try:
            line = input("you> ")
        except (EOFError, KeyboardInterrupt):
            line = "exit"
        if line.strip().lower() in ("exit", "quit"):
            break
        try:
            print("coach>", agent.ask(line))
        except (InputError, LLMError) as e:
            print(f"Error: {e}")
        except KeyboardInterrupt:
            print("\nStopped.")
            break
        except Exception as e:
            # One broken turn must not lose the whole session and its report.
            print(f"Error: something went wrong ({type(e).__name__}: {e}). Send your message again.")

    text, path = agent.finish()
    print()
    print(text)
    print(f"Saved to {path}")
    return 0
