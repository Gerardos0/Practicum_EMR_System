import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import CensusRow from "./CensusRow";
import { SIMULATION_LABEL, SimulationBanner } from "./SimulationMode";

afterEach(cleanup);

describe("simulation marking", () => {
  it("shows the SIMULATION MODE banner", () => {
    render(<SimulationBanner detail="Sim lab check-in" />);
    expect(screen.getByTestId("simulation-banner").textContent).toContain(SIMULATION_LABEL);
  });

  it("badges simulation rows only", () => {
    const { rerender } = render(<ul><CensusRow initials="AB" title="Doe, Ann" ariaLabel="row" simulation /></ul>);
    expect(screen.queryByTestId("simulation-badge")).not.toBeNull();
    rerender(<ul><CensusRow initials="AB" title="Doe, Ann" ariaLabel="row" /></ul>);
    expect(screen.queryByTestId("simulation-badge")).toBeNull();
  });
});
