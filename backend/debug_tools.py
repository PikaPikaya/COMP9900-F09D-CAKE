"""Debug script to check tool registration"""

import os
from dotenv import load_dotenv

# Load .env
load_dotenv()

print("=== Environment Check ===")
print(f"LINKED_GMAIL: {os.getenv('LINKED_GMAIL')}")
print(f"GOOGLE_SCOPES: {os.getenv('GOOGLE_SCOPES')}")
print()

# Import after loading env
from connectonion import Gmail, Memory, WebFetch

print("=== Creating Tool Instances ===")
try:
    gmail = Gmail()
    print("✓ Gmail instance created")
except Exception as e:
    print(f"✗ Gmail failed: {e}")
    exit(1)

try:
    memory = Memory(memory_file="data/memory.md")
    print("✓ Memory instance created")
except Exception as e:
    print(f"✗ Memory failed: {e}")

try:
    web = WebFetch()
    print("✓ WebFetch instance created")
except Exception as e:
    print(f"✗ WebFetch failed: {e}")

print()

# Now create agent
from connectonion import Agent

print("=== Creating Agent with Tools ===")
tools = [gmail, memory, web]
agent = Agent(
    name="test-agent", tools=tools, model="co/gemini-3-flash-preview", quiet=True
)

print(f"Agent created with {len(agent.tools._tools)} tools")
print("\nRegistered tools:")
for tool_name in sorted(agent.tools._tools.keys()):
    print(f"  - {tool_name}")

print("\nRegistered instances:")
for inst_name in sorted(agent.tools._instances.keys()):
    print(f"  - {inst_name}: {type(agent.tools._instances[inst_name]).__name__}")

# Check if get_all_contacts exists
if "get_all_contacts" in agent.tools._tools:
    print("\n✓ get_all_contacts tool found!")
else:
    print("\n✗ get_all_contacts tool NOT found")
