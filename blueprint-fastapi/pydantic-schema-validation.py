# ─────────────────────────────────────────────────────────────
# STEP 3: Pydantic Schema + LLM (Gemini-style) in FastAPI
#
# Run:  uvicorn pydantic-schema-validation:app --reload
#       (from inside blueprint-fastapi/; then open /docs)
#
# Concepts covered:
#   - ONE Pydantic model = API response contract AND LLM output schema
#   - Request body model (what the client sends)
#   - Passing the schema to the LLM (Gemini: response_schema=Model)
#   - Validating the LLM's raw JSON back into the model
#   - Handling bad LLM output (ValidationError -> 502)
#   - response_model so FastAPI filters/documents the output
#
# NOTE: No Gemini SDK is used. call_llm() is a fake that returns a JSON
#       string, exactly like `response.text` from Gemini would.
# ─────────────────────────────────────────────────────────────

import json
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ValidationError

app = FastAPI(title="LLM + Pydantic Blueprint", version="1.0.0")


# ── 1. Schemas ────────────────────────────────────────────────
# THREE contracts, three models (they CAN and often SHOULD differ):
#   Request model   (RecipeRequest)  client -> API    FastAPI body validation
#   LLM model       (Recipe)         LLM -> server    response_schema + model_validate_json
#   Response model  (response_model) API -> client    FastAPI output filter + /docs
#
# Here Recipe is reused for LLM output AND API response because they are
# identical (fine for a prototype). Split them when:
#   - API adds server-side fields (id, created_at, usage) the LLM shouldn't make
#   - LLM returns extras (reasoning, confidence) you log but don't expose
#   - Gemini's schema subset needs a simpler model than your strict API rules
#   - You want to change prompt/LLM schema without breaking API clients
#
#   class RecipeLLMOutput(BaseModel): ...      # what the LLM fills in
#   class RecipeResponse(BaseModel): ...       # what the client receives
#
#   @app.post("/recipes", response_model=RecipeResponse)
#   def generate_recipe(body: RecipeRequest):
#       llm = RecipeLLMOutput.model_validate_json(call_llm(body.prompt))
#       return RecipeResponse(id=str(uuid4()), **llm.model_dump())
#
# The output schema: what we WANT the LLM to return.
# Field(description=...) matters — the LLM reads these as instructions.
class Ingredient(BaseModel):
    name: str = Field(description="Ingredient name, e.g. 'flour'")
    quantity: str = Field(description="Amount with unit, e.g. '2 cups'")


class Recipe(BaseModel):
    title: str = Field(description="Short recipe title")
    difficulty: Literal["easy", "medium", "hard"]
    prep_minutes: int = Field(ge=0, description="Prep time in minutes")
    ingredients: list[Ingredient]


# The input schema: what the API CLIENT sends us.
class RecipeRequest(BaseModel):
    prompt: str = Field(min_length=3, examples=["a quick pancake recipe"])
    simulate_bad_output: bool = False  # demo only: forces invalid LLM JSON


# ── 2. Fake LLM ───────────────────────────────────────────────
# Real Gemini SDK (google-genai) equivalent — this is the part you'd swap in:
#
#   from google import genai
#   client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
#
#   def call_llm(prompt: str) -> str:
#       response = client.models.generate_content(
#           model="gemini-2.5-flash",
#           contents=prompt,
#           config={
#               "response_mime_type": "application/json",
#               "response_schema": Recipe,   # <- Pydantic class passed directly
#           },
#       )
#       return response.text                 # JSON string
#       # response.parsed would already be a Recipe instance
#
# Gemini converts Recipe -> a JSON Schema (similar to
# Recipe.model_json_schema(), but it uses its own OpenAPI-subset, so some
# constraints like ge= may not be enforced by the model) and constrains the
# output to it. /schema below is for illustration only.
#
# Sync vs async: this plain `def` route is fine with a blocking SDK call
# (FastAPI runs it in a threadpool). If you switch to `async def`, use
# `await client.aio.models.generate_content(...)` instead.
def call_llm(prompt: str, bad: bool = False) -> str:
    if bad:
        # Missing 'ingredients', invalid 'difficulty', negative minutes
        return json.dumps({"title": "Oops", "difficulty": "impossible", "prep_minutes": -5})
    return json.dumps(
        {
            "title": f"Recipe for: {prompt}",
            "difficulty": "easy",
            "prep_minutes": 10,
            "ingredients": [
                {"name": "flour", "quantity": "1 cup"},
                {"name": "milk", "quantity": "1 cup"},
            ],
        }
    )


# ── 3. Routes ─────────────────────────────────────────────────
# GET vs POST (quick reference)
#   GET  = read. Input via URL only (path/query params). No side effects,
#          safe to repeat, cacheable.          e.g. GET /schema
#   POST = send data to process/create. Input via JSON body (Pydantic model).
#          Side effects OK, not cached.        e.g. POST /recipes
#   LLM calls use POST: structured/long input, costly, non-deterministic,
#   and prompts shouldn't end up in URLs/logs.
#
# Clients discover the schemas from /docs (Swagger UI) and /openapi.json.

# See the exact JSON Schema that would be handed to the LLM.
@app.get("/schema")
def get_schema():
    return Recipe.model_json_schema()


# Main route:
#   request body  -> validated by RecipeRequest (FastAPI does this)
#   LLM raw text  -> validated by Recipe (WE do this — never trust LLM output)
#   response      -> filtered/documented via response_model=Recipe
@app.post("/recipes", response_model=Recipe)
def generate_recipe(body: RecipeRequest):
    raw = call_llm(body.prompt, bad=body.simulate_bad_output)

    try:
        # Parses JSON + validates types/constraints in one step.
        # Even with schema-constrained output, validate: it enforces
        # constraints like ge=0 and guards against truncated/odd responses.
        return Recipe.model_validate_json(raw)
    except ValidationError as e:
        # The CLIENT sent a valid request; the UPSTREAM (LLM) failed -> 502.
        # Don't leak raw LLM output; return field-level errors only.
        raise HTTPException(
            status_code=502,
            detail={"message": "LLM returned invalid output", "errors": e.errors(include_url=False, include_input=False)},
        )


# ── Try it ────────────────────────────────────────────────────
#   curl localhost:8000/schema
#
#   curl -X POST localhost:8000/recipes \
#        -H "Content-Type: application/json" \
#        -d '{"prompt": "pancakes"}'
#
#   # Trigger validation failure (502):
#   curl -X POST localhost:8000/recipes \
#        -H "Content-Type: application/json" \
#        -d '{"prompt": "pancakes", "simulate_bad_output": true}'
#
#   # Client-side validation failure (422, prompt too short):
#   curl -X POST localhost:8000/recipes \
#        -H "Content-Type: application/json" -d '{"prompt": "a"}'
