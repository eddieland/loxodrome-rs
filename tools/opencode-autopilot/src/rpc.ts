export const rpc = {
  id: "check-autopilot",
  methods: {
    status: { input: { type: "string" }, output: { type: "string" } }
  },
  events: {
    changed: { schema: { type: "object", properties: { sessionID: { type: "string" } }, required: ["sessionID"] } }
  }
} as const
