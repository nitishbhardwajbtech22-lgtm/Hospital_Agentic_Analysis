import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from scipy.optimize import minimize
import sqlite3
import datetime

class AnalyticsEngine:
    def __init__(self, db_path='hospital.db'):
        self.db_path = db_path

    def get_data(self, table, metric_col, date_col='date'):
        conn = sqlite3.connect(self.db_path)
        query = f"SELECT {date_col}, SUM({metric_col}) as val FROM {table} GROUP BY {date_col} ORDER BY {date_col}"
        df = pd.read_sql_query(query, conn)
        conn.close()
        df[date_col] = pd.to_datetime(df[date_col])
        return df

    def forecast(self, metric, horizon_days=7):
        # Infer table from metric or use generic mapping
        table = 'revenue' if 'revenue' in metric.lower() else 'cost' if 'cost' in metric.lower() else 'admission'
        # precise mapping
        col_map = {
            'revenue': 'total_gross_revenue',
            'cost': 'total_direct_cost',
            'admission': 'admission_nos'
        }
        target_col = col_map.get(metric.lower(), 'total_gross_revenue')
        
        df = self.get_data(table, target_col)
        if df.empty:
            return "No data found for forecasting."

        # Prepare X (ordinal date) and y
        df['ordinal'] = df['date'].map(datetime.datetime.toordinal)
        X = df[['ordinal']]
        y = df['val']

        model = LinearRegression()
        model.fit(X, y)

        last_date = df['date'].max()
        future_dates = [last_date + datetime.timedelta(days=i) for i in range(1, horizon_days + 1)]
        future_X = [[d.toordinal()] for d in future_dates]
        
        preds = model.predict(future_X)
        
        results = []
        for d, p in zip(future_dates, preds):
            results.append({"date": d.strftime("%Y-%m-%d"), "forecast": round(p, 2)})
            
        return results

    def simulate(self, scenario_params):
        """
        params: {'revenue_change_pct': 0.10, 'cost_change_pct': -0.05}
        """
        conn = sqlite3.connect(self.db_path)
        # Get baseline last month
        rev_df = pd.read_sql("SELECT SUM(total_gross_revenue) as val FROM revenue", conn)
        cost_df = pd.read_sql("SELECT SUM(total_direct_cost) as val FROM cost", conn)
        conn.close()
        
        baseline_rev = rev_df['val'].iloc[0] or 0
        baseline_cost = cost_df['val'].iloc[0] or 0
        baseline_profit = baseline_rev - baseline_cost
        baseline_margin = (baseline_profit / baseline_rev) * 100 if baseline_rev else 0
        
        # Apply changes
        rev_change = scenario_params.get('revenue_change_pct', 0)
        cost_change = scenario_params.get('cost_change_pct', 0)
        
        new_rev = baseline_rev * (1 + rev_change)
        new_cost = baseline_cost * (1 + cost_change)
        new_profit = new_rev - new_cost
        new_margin = (new_profit / new_rev) * 100 if new_rev else 0
        
        bps_change = (new_margin - baseline_margin) * 100
        
        return {
            "baseline": {"revenue": baseline_rev, "profit": baseline_profit, "margin_pct": baseline_margin},
            "simulated": {"revenue": new_rev, "profit": new_profit, "margin_pct": new_margin},
            "impact": {"profit_delta": new_profit - baseline_profit, "margin_bps_change": bps_change}
        }

    def optimize_goal(self, target_growth_pct, constraint_max_cost_increase_pct=0.05):
        """
        Goal: Achieve X% Revenue Growth.
        Variables: Price Increase (0-20%), Volume Increase (marketing) (0-20%)
        Constraint: Cost increases with Volume (and marketing spend)
        Simple model:
        Revenue = BaseRev * (1 + price_inc) * (1 + vol_inc)
        Cost = BaseCost + (BaseCost * vol_inc * 0.5 [variable cost])
        Maximize: Probability of success (dummy) or minimize distance to target.
        Actually, prompt asks: "Suggest minimal KPI adjustments (e.g. vol/price) to achieve growth"
        Minimize: (price_inc^2 + vol_inc^2) -> minimal disruption
        Subject to: Revenue >= Target
        """
        conn = sqlite3.connect(self.db_path)
        rev = pd.read_sql("SELECT SUM(total_gross_revenue) as val FROM revenue", conn).iloc[0]['val']
        conn.close()
        
        target_rev = rev * (1 + target_growth_pct)
        
        # x[0] = price_increase, x[1] = volume_increase
        def objective(x):
            return x[0]**2 + x[1]**2 # Minimize total change magnitude
            
        def constraint(x):
            # Revenue = Base * (1+p) * (1+v)
            # We want Revenue >= Target
            return (rev * (1 + x[0]) * (1 + x[1])) - target_rev

        bnds = ((0, 0.5), (0, 0.5)) # Max 50% changes
        cons = ({'type': 'ineq', 'fun': constraint})
        
        res = minimize(objective, [0.0, 0.0], method='SLSQP', bounds=bnds, constraints=cons)
        
        if res.success:
            return {
                "suggested_adjustments": {
                    "price_increase_pct": round(res.x[0]*100, 2),
                    "volume_increase_pct": round(res.x[1]*100, 2)
                },
                "projected_revenue": rev * (1 + res.x[0]) * (1 + res.x[1])
            }
        else:
            return "Optimization failed to find a solution within constraints."
