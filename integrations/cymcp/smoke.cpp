// Native host contract test; also runs on Android without Python.
#include <cymcp/core.hpp>
#include <iostream>
extern "C" {
char* cc_create(const char*, void (*)(const char*, void*), void**);
void cc_reply(void*, const char*);
void cc_free(char*);
void cc_destroy(void*);
void* cc_request(const char*, const char*);
void cc_request_free(void*);
char* cc_invoke(void*, void*, const char*, const char*);
char* cc_resource(void*, const char*, const char*, std::size_t);
}
using cymcp::Json;
namespace {
int calls = 0, reads = 0;
Json unpack(char* data) {
    auto value = Json::parse(data);
    cc_free(data);
    if (value.contains("error")) throw std::runtime_error(value.dump());
    return value.at("result");
}
void check(bool value) { if (!value) throw std::runtime_error("Bridge assertion failed"); }
void callback(const char* raw, void* target) {
    auto request = Json::parse(raw);
    Json value = true;
    if (request["kind"] == "call") { ++calls; value = "before\nERROR one\nafter\nERROR two\nend"; }
    if (request["kind"] == "document") { ++reads; value = "AI guide"; }
    cc_reply(target, Json{{"result", value}}.dump().c_str());
}
}
int main() {
    void* host = nullptr;
    void* ctx = cc_request("test-owner", "test-request");
    try {
        Json config = {{"operations", Json::array({{
            {"name", "probe.diagnostics"}, {"description", "Find diagnostic errors"},
            {"inputSchema", {{"type", "object"}}}}})},
            {"documentation", Json::array({{{"id", "ai"}, {"title", "AI guide"},
                {"uri", "app://ai"}, {"kind", "ai"}, {"format", "markdown"}}})}};
#ifdef CC_TEST_CODE_MODE
        config["code_mode"] = true;
#endif
        auto catalogue = unpack(cc_create(config.dump().c_str(), callback, &host));
        check(catalogue.size() == (config.value("code_mode", false) ? 6 : 5));
        unpack(cc_resource(host, "app://ai", "text/markdown", 8));
        auto invoke = [&](const char* name, Json args) { return unpack(cc_invoke(host, ctx, name, args.dump().c_str())); };
        auto groups = invoke("cy_tools_search", {{"view", "categories"}});
        check(groups["total_functions"] == 1 && groups["categories"][0]["name"] == "probe");
        auto docs = invoke("cy_tools_search", {{"view", "documentation"}});
        check(docs["documentation"][0]["readable"] == true && reads == 0);
        invoke("cy_resources_read", {{"uri", "app://ai"}});
        check(reads == 1);
        Json grep = {{"text", "error"}, {"ignore_case", true}, {"context_lines", 1}, {"limit", 1}};
        auto first = invoke("cy_tools_call", {{"name", "probe.diagnostics"}, {"grep", grep}});
        check(first["matches"][0]["line"] == 2 && calls == 1);
        grep["uri"] = first["resource"]["uri"]; grep["cursor"] = first["nextCursor"];
        auto next = invoke("cy_resources_grep", grep);
        check(next["matches"][0]["line"] == 4 && calls == 1);
#ifdef CC_TEST_CODE_MODE
        auto chain = invoke("cy_tools_execute", {{"code", "const a = await tools.call('probe.diagnostics', {}); const b = await tools.call('probe.diagnostics', {}); return [a.length,b.length];"}});
        check(chain["calls"] == 2 && calls == 3);
#endif
        cc_request_free(ctx); cc_destroy(host);
        std::cout << "Application bridge passed\n";
        return 0;
    } catch (const std::exception& error) {
        cc_request_free(ctx); cc_destroy(host);
        std::cerr << error.what() << '\n'; return 1;
    }
}
