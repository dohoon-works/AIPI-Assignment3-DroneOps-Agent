# ui.py  –  Simple web chat interface (optional)
#
# Run:  streamlit run ui.py

import streamlit as st
from agent import agent_chat

st.set_page_config(page_title="DroneOps Agent", page_icon="🚁")
st.title("🚁 DroneOps Agent")
st.caption("AI-powered drone delivery planner")

# Sidebar with example prompts
with st.sidebar:
    st.markdown("**Try these:**")
    st.markdown('- "Solve the default example"')
    st.markdown('- "Simulate the plan"')
    st.markdown('- "What if battery starts low?"')
    st.markdown('- "Analyze the efficiency"')
    if st.button("Reset Chat"):
        st.session_state.messages = []
        st.session_state.history = []
        st.rerun()

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []   # display messages
    st.session_state.history  = []   # Claude conversation history

# Show chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="🚁" if msg["role"] == "assistant" else None):
        st.markdown(msg["content"])

# Chat input
if prompt := st.chat_input("Ask about drone delivery planning..."):
    # Show user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Get agent response
    with st.chat_message("assistant", avatar="🚁"):
        with st.spinner("Thinking..."):
            try:
                response, tool_log = agent_chat(prompt, st.session_state.history)
            except Exception as e:
                response = f"Error: {e}"
                tool_log = []

        # Show tool calls
        for tl in tool_log:
            with st.expander(f"🔧 {tl['tool']}", expanded=False):
                st.json(tl["output"])

        st.markdown(response)

    st.session_state.messages.append({"role": "assistant", "content": response})
