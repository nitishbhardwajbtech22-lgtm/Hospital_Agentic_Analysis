import sys
import json
from agent_core import Agent

def main():
    print("Welcome to the Hospital Operations Analytics Co-pilot.")
    print("Type 'exit' or 'quit' to stop.")
    print("-" * 50)
    
    agent = Agent()
    
    while True:
        try:
            user_input = input("\n>> ")
            if user_input.lower() in ['exit', 'quit']:
                break
                
            if not user_input.strip():
                continue
                
            response = agent.process(user_input)
            
            print(f"\n[INTENT]: {response['intent']}")
            print(f"[PARAMS]: {response['params']}")
            print("-" * 20)
            
            result = response['result']
            if isinstance(result, list) or isinstance(result, dict):
                print(json.dumps(result, indent=2))
            else:
                print(str(result))
                
        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    main()
