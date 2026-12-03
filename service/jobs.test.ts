import { expect, test } from "bun:test";

// who runs the background work: this service, always (3.2: no window takes it), unless OUROBOROS_JOBS=off
delete process.env.OUROBOROS_JOBS;
const { jobsOn, agentMachines } = await import("./jobs.ts");

test("the service runs the background work unless it is told not to", () => {
  expect(jobsOn()).toBe(true);
  process.env.OUROBOROS_JOBS = "off";
  expect(jobsOn()).toBe(false);
  delete process.env.OUROBOROS_JOBS;
});

test("other machines running an Assistant or a revivable agent get ticked (it comes back after a crash)", () => {
  expect(agentMachines([
    { address: "t1", state: "live", labels: { "ouroboros.role": "coordinator" } },
    { address: "vm/t2", state: "live", labels: { "ouroboros.role": "coordinator" } },
    { address: "box/t3", state: "live", labels: { "ouroboros.resume": "{}" } },
    { address: "old/t4", state: "finished", labels: { "ouroboros.role": "coordinator" } },
    { address: "plain/t5", state: "live", labels: {} },
  ]).sort()).toEqual(["box", "vm"]);
});
