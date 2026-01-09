import sqlite3
import json
import requests
import re
from analytics_engine import AnalyticsEngine

DB_NAME = 'hospital.db'
LLM_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama3" 

class DatabaseManager:
    def __init__(self, db_path=DB_NAME):
        self.db_path = db_path

    def execute_query(self, query, params=()):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            matched = False
            if query.strip().upper().startswith("SELECT"):
                 matched = True
            
            cursor.execute(query, params)
            if matched:
                cols = [description[0] for description in cursor.description]
                results = cursor.fetchall()
                conn.close()
                return cols, results
            else:
                conn.commit()
                conn.close()
                return None
        except Exception as e:
            conn.close()
            raise e

class AuditLogger:
    def __init__(self, db_manager):
        self.db = db_manager

    def log(self, user_query, intent, sql, reasoning, status="SUCCESS"):
        try:
            self.db.execute_query('''
                INSERT INTO audit_log (user_query, intent, generated_sql, reasoning, status)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_query, intent, sql, str(reasoning), status))
        except Exception as e:
            print(f"Audit Log Failed: {e}")

class IntentParser:
    def parse(self, query):
        system_prompt = """You are an AI assistant for hospital analytics. 
        Classify the User Query into one of these intents and extract parameters:
        1. SQL_QUERY: General data questions.
        2. FORECAST: Requests to predict future. Params: "metric" (revenue/cost/admission), "horizon" (days).
        3. SIMULATION: What-if scenarios. Params: "revenue_change_pct" (decimal, e.g. 0.10), "cost_change_pct", "admission_change_pct".
        4. OPTIMIZATION: Goal-seek. Params: "target_growth_pct" (decimal).
        
        Return ONLY valid JSON:
        {
            "intent": "FORECAST",
            "parameters": {"metric": "revenue", "horizon": 7},
            "reasoning": "..."
        }
        """
        
        prompt = f"{system_prompt}\nUser Query: {query}\nJSON:"
        
        try:
            # Try calling LLM (Ollama)
            response = requests.post(LLM_URL, json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": False,
                "format": "json"
            }, timeout=30) # Increased timeout to ensure Llama 3 has time to respond
            
            if response.status_code == 200:
                return response.json()['response']
        except:
            pass
        
        # Fallback
        return self.heuristic_fallback(query)

    def heuristic_fallback(self, query):
        q = query.lower()
        if "forecast" in q or "predict" in q:
            # Extract horizon
            days = 7
            match = re.search(r'(\d+)\s*days', q)
            if match: days = int(match.group(1))
            
            metric = "revenue"
            if "cost" in q: metric = "cost"
            if "admission" in q: metric = "admission"
            
            return json.dumps({
                "intent": "FORECAST", 
                "parameters": {"metric": metric, "horizon": days}, 
                "reasoning": "Keyword match (Forecast)"
            })
            
        elif "what if" in q or "simulate" in q:
            # Extract percentages: "expenses increase by 10%"
            # Very basic regex parser
            params = {}
            # Cost
            cost_match = re.search(r'(cost|expense)s?.*?(increase|decrease).*?(\d+)%', q)
            if cost_match:
                factor = 1 if cost_match.group(2) == 'increase' else -1
                params['cost_change_pct'] = int(cost_match.group(3)) / 100.0 * factor
                
            # Revenue
            rev_match = re.search(r'(revenue).*?(increase|decrease).*?(\d+)%', q)
            if rev_match:
                factor = 1 if rev_match.group(2) == 'increase' else -1
                params['revenue_change_pct'] = int(rev_match.group(3)) / 100.0 * factor
                
            return json.dumps({
                "intent": "SIMULATION", 
                "parameters": params, 
                "reasoning": "Keyword match (Simulation)"
            })
            
        elif "optimize" in q or "target" in q or "goal" in q or "achieve" in q:
            target = 0.10
            match = re.search(r'(\d+)%', q)
            if match: target = int(match.group(1)) / 100.0
            
            return json.dumps({
                "intent": "OPTIMIZATION", 
                "parameters": {"target_growth_pct": target}, 
                "reasoning": "Keyword match (Optimization)"
            })
            
        else:
            return json.dumps({"intent": "SQL_QUERY", "parameters": {}, "reasoning": "Default SQL"})

class Agent:
    def __init__(self):
        self.db = DatabaseManager()
        self.audit = AuditLogger(self.db)
        self.parser = IntentParser()
        self.engine = AnalyticsEngine()

    def process(self, query):
        # 1. Parse Intent
        raw_intent = self.parser.parse(query)
        try:
            parsed = json.loads(raw_intent)
        except:
             # Basic cleanup
            clean_json = re.sub(r'```json\s*|\s*```', '', raw_intent)
            try:
                parsed = json.loads(clean_json)
            except:
                parsed = {"intent": "SQL_QUERY", "parameters": {}, "reasoning": "Parse Error"}

        intent = parsed.get("intent", "SQL_QUERY")
        params = parsed.get("parameters", {})
        
        result = None
        
        # 2. Route
        if intent == "FORECAST":
            result = self.engine.forecast(params.get('metric', 'revenue'), params.get('horizon', 7))
        elif intent == "SIMULATION":
            result = self.engine.simulate(params)
        elif intent == "OPTIMIZATION":
            result = self.engine.optimize_goal(params.get('target_growth_pct', 0.10))
        elif intent == "SQL_QUERY":
            result = "SQL Query generation not fully implemented in demo mode (requires active LLM). Showing schema."
            # In a real app we'd pass 'query' to an LLM to get SQL.
        
        # 3. Log
        self.audit.log(query, intent, "", str(result)[:500], "PROCESSED")
        
        return {
            "intent": intent,
            "params": params,
            "result": result
        }

if __name__ == "__main__":
    print("Agent ready.")
