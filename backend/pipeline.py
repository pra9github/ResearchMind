from backend.agents import build_reader_agent, build_search_agent, writer_chain, critic_chain
import re
from langchain_core.messages import ToolMessage

def get_text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")

def get_tool_outputs(result: dict) -> str:
    return "\n\n".join(get_text(m.content) for m in result["messages"] if isinstance(m, ToolMessage))

def extract_urls(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r'https?://[^\s\'"\)\]>,]+', text)))

def run_research_pipeline(topic: str) -> dict:

    state = {}

    # Search Agent Working
    print("\n" + "="*50)
    print("Step 1 - Search agent is working...")
    print("="*50)

    search_agent = build_search_agent()
    search_result = search_agent.invoke({
        "messages" : [("user", f"Find recent, reliable and detailed information about: {topic}")]
    })

    # state["search_results"] = search_result['messages'][-1].content

    raw_search = get_tool_outputs(search_result)
    state["search_results"] = get_text(search_result['messages'][-1].content)
    state["urls"] = extract_urls(raw_search)

    print("\n Search Result: ", state["search_results"])

    # Step 2 - Reader Agent
    print("\n" + "="*50)
    print("Step 2 - Reader agent is scraping top resources...")
    print("="*50)

    reader_agent = build_reader_agent()
    # reader_result = reader_agent.invoke({
    #     "messages" : [("user",
    #         f"Based on the following search results about '{topic}', "
    #         f"Pick the most relevant URL and scrape it for deeper content. \n\n"
    #         f"Search Results:\n{state['search_results'][:800]}"

    #     )]
    # })

    if state["urls"]:
        reader_result = reader_agent.invoke({
            "messages": [("user",
                f"Scrape these URLs for detailed content about '{topic}':\n"
                + "\n".join(state["urls"][:3])
            )]
        })
        state["scraped_content"] = get_text(reader_result["messages"][-1].content)
        raw_reader = get_tool_outputs(reader_result)
    else:
        state["scraped_content"] = "No URLs were available to scrape."
        raw_reader = state["scraped_content"]

    print("\n Scraped Content: \n", state['scraped_content'])

    # Step 3 - Writer Chain

    print("\n" + "="*50)
    print("Step 3 - Writer is drafting a report...")
    print("="*50)

    research_combined = (
        f"Search source results:\n{raw_search}\n\n"
        f"Page contents returned by the reader's tool:\n{raw_reader}\n\n"
        f"Reader summary:\n{state['scraped_content']}"
    )

    state["report"] = writer_chain.invoke({
        "topic" : topic,
        "research" : research_combined
    })

    print("\n Final Report \n", state['report'])

    # Critic Report 

    print("\n" + "="*50)
    print("Step 4 - Critic is reviewing the report ...")
    print("="*50)

    state["feedback"] = critic_chain.invoke({
        "report" : state['report'],
        "research": research_combined,
    })

    print("\n Critic Report : \n", state['feedback'])

    return state


# ---------- Streaming version (used by the web API) ----------
NUM_URLS = 2


def stream_pipeline(topic: str):
    """Same four steps as run_research_pipeline, but yields progress events
    so a UI can show live status instead of waiting for the whole run."""
    step = 0
    try:
        yield {"type": "step", "index": 0, "status": "running"}
        search_result = build_search_agent().invoke({
            "messages": [("user", f"Find recent, reliable and detailed information about: {topic}")]
        })
        raw_search = get_tool_outputs(search_result)
        search_summary = get_text(search_result["messages"][-1].content)
        urls = extract_urls(raw_search)
        yield {"type": "step", "index": 0, "status": "done"}

        step = 1
        yield {"type": "step", "index": 1, "status": "running"}
        if urls:
            reader_result = build_reader_agent().invoke({
                "messages": [("user",
                    f"Scrape these URLs for detailed content about '{topic}':\n"
                    + "\n".join(urls[:NUM_URLS]))]
            })
            scraped = get_text(reader_result["messages"][-1].content)
            raw_reader = get_tool_outputs(reader_result)
        else:
            scraped = "No URLs were available to scrape."
            raw_reader = scraped
        yield {"type": "step", "index": 1, "status": "done"}

        step = 2
        yield {"type": "step", "index": 2, "status": "running"}
        research = (
            f"Search source results:\n{raw_search}\n\n"
            f"Page contents returned by the reader's tool:\n{raw_reader}\n\n"
            f"Reader summary:\n{scraped}"
        )
        report = get_text(writer_chain.invoke({"topic": topic, "research": research}))
        yield {"type": "step", "index": 2, "status": "done"}

        step = 3
        yield {"type": "step", "index": 3, "status": "running"}
        feedback = get_text(critic_chain.invoke({"report": report, "research": research}))
        yield {"type": "step", "index": 3, "status": "done"}

        yield {"type": "result", "data": {
            "topic": topic,
            "report": report,
            "feedback": feedback,
            "search_results": search_summary,
            "scraped_content": scraped,
            "urls": urls,
        }}
    except Exception as e:
        yield {"type": "error", "step": step, "message": str(e)}    

if __name__ == "__main__":
    topic = input("\n Enter a research topic: ")
    run_research_pipeline(topic)
    