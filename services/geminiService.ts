import { GoogleGenAI } from "@google/genai";
import type { AIGenerateContentRequest } from '../types';

if (!process.env.API_KEY) {
  console.warn("API_KEY environment variable not set. AI features will be disabled.");
}

const ai = new GoogleGenAI({ apiKey: process.env.API_KEY });

export const getFinancialInsights = async (
  scenario: AIGenerateContentRequest
): Promise<string> => {
    if (!process.env.API_KEY) {
      return "AI insights are unavailable. Please configure the API Key.";
    }

  const prompt = `
    A homeowner is exploring what kind of house they can afford by selling their current home, paying off debt, and targeting a new desired monthly payment. Here is their scenario:
    - Current combined monthly mortgage and debt payments: $${(scenario.currentMortgagePayment + scenario.totalDebtPayment).toLocaleString()}
    - Total debt to be paid off (e.g., credit cards): $${scenario.totalDebt.toLocaleString()}
    - Cash available for down payment on a new home (from home equity after paying off debt): $${scenario.downPayment.toLocaleString()}
    - Desired new total monthly mortgage payment (PITI): $${scenario.newTotalPayment.toLocaleString()}
    - New mortgage interest rate: ${scenario.newInterestRate}%
    - Affordable new home price calculated based on the desired payment: $${scenario.affordableHomePrice.toLocaleString()}

    Based on this, provide a short, encouraging summary (3-4 sentences, in markdown format) about the potential benefits of this financial move. 
    Focus on positives like consolidating debt, achieving their target payment, and improving their living situation by being able to afford a new home.
    For example: "This move could be a powerful step towards financial freedom, allowing you to pay off significant debt and upgrade your home, all while aiming for a monthly payment that fits your budget."
    Do not give direct financial advice or guarantee any outcomes. Just summarize the potential positive aspects of the numbers provided.
    Start the summary with a heading like "### Your Financial Snapshot".
  `;

  try {
    const response = await ai.models.generateContent({
      model: 'gemini-2.5-flash',
      contents: prompt,
    });
    return response.text;
  } catch (error) {
    console.error("Error generating financial insights:", error);
    return "There was an error generating AI insights. Please try again.";
  }
};
