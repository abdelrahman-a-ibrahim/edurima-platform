import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Home from "./page";

describe("Home page", () => {
  it("shows the Edurima name and slogan", () => {
    // Render the page component in jsdom and look for its visible text.
    render(<Home />);
    expect(screen.getByRole("heading", { name: "Edurima" })).toBeInTheDocument();
    expect(screen.getByText("Understand. Build. Grow.")).toBeInTheDocument();
  });
});
