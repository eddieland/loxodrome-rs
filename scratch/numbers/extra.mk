number-module: kinds
	@$(schema) typescript tests/park/schema.toml > tests/park/kinds.ts
	@$(call build-$(LANG_RULE),$(NAME))
build-rs = $(call rust,tests/park,$(1),target/$(1).rs.wasm)
build-ts = $(call script,tests/park,$(1),target/$(1).ts.wasm)
