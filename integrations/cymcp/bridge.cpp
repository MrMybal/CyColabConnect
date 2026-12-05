// The C ABI owns all buffers. Python callbacks only copy into cc_reply during
// their invocation; no Python object or allocator crosses the ABI boundary.
#include <cymcp/resources.hpp>
#include <cymcp/insight.hpp>
#ifdef CYMCP_HAS_CODE_MODE
#include <cymcp/code_mode.hpp>
#endif
#if CYMCP_INSIGHT_ENABLED
#include <CyInsightLib/CyInsight.hpp>
#endif
#include <cstring>

#ifdef _WIN32
#define CC_API extern "C" __declspec(dllexport)
#else
#define CC_API extern "C" __attribute__((visibility("default")))
#endif
using namespace cymcp;
using Callback = void (*)(const char*, void*);
namespace {
char* copy(const std::string& value) {
    auto* out = new char[value.size() + 1];
    std::memcpy(out, value.c_str(), value.size() + 1);
    return out;
}
template<class F> char* result(F&& fn) noexcept {
    try { return copy(Json{{"result", fn()}}.dump()); }
    catch (const Error& e) { return copy(Json{{"error", {{"code", e.code}, {"message", e.what()}}}}.dump()); }
    catch (...) { return copy(R"({"error":{"code":"HostError","message":"Native bridge failed"}})"); }
}
struct Host {
#if CYMCP_INSIGHT_ENABLED
    // Declared first, stopped last, after gateways and their workers.
    cyi::Session session;
#endif
    Callback callback;
    std::shared_ptr<Registry> operations;
    std::shared_ptr<ResourceRegistry> resources;
    std::shared_ptr<ToolGateway> gateway;
#ifdef CYMCP_HAS_CODE_MODE
    std::shared_ptr<CodeModeGateway> code;
#endif
    std::shared_ptr<const Registry> exposed;
    Json request(Json message, const CallContext& ctx = {}) const {
        ctx.cancellation.check();
        message["request_id"] = ctx.request_id;
        message["principal"] = ctx.principal;
        std::string response;
        callback(message.dump().c_str(), &response);
        ctx.cancellation.check();
        auto value = parse_json(response, 64 * 1024 * 1024);
        if (value.contains("error"))
            throw Error(value["error"].value("code", "HostError"),
                        value["error"].value("message", "Host operation failed"));
        return value.at("result");
    }
    explicit Host(Callback cb, const Json& config) : callback(cb) {
#if CYMCP_INSIGHT_ENABLED
        auto trace = config.value("trace_file", "");
        if (!trace.empty()) {
            cyi::Config options;
            options.file = trace;
            std::string error;
            if (!session.Start(options, error)) throw Error("TraceFailed", "Cannot start application trace");
        }
#else
        if (!config.value("trace_file", "").empty())
            throw Error("Unsupported", "Build with CYMCP_ENABLE_INSIGHT=ON for tracing");
#endif
        Policy policy([this](const CallContext& ctx, const std::string& name, const Json& args) {
            return !ctx.principal.empty() && request({{"kind", "authorize"}, {"name", name},
                         {"arguments", args}}, ctx).get<bool>() ? Decision::allow : Decision::deny;
        });
        operations = std::make_shared<Registry>(policy);
        ResourceOptions storage; // bounded memory, no implicit filesystem spooling
        resources = std::make_shared<ResourceRegistry>(policy, storage);
        auto validation = std::make_shared<SchemaValidation>();
        validation->check = [this](const Json& schema) {
            request({{"kind", "check_schema"}, {"schema", schema}});
        };
        validation->validate = [this](const Json& value, const Json& schema) {
            request({{"kind", "validate"}, {"schema", schema}, {"value", value}});
        };
        for (const auto& entry : config.at("operations")) {
            Operation op;
            op.name = entry.at("name");
            op.description = entry.at("description");
            op.input_schema = entry.at("inputSchema");
            op.output_schema = entry.value("outputSchema", Json::object());
            op.read_only = entry.value("read_only", false);
            op.schema_validation = validation; // exact FastMCP JSON Schema dialect
            auto name = op.name;
            op.handler = [this, name](const Json& args, const CallContext& ctx) {
                CYMCP_INSIGHT_SCOPE("ColabConnect/NativeCall");
                return request({{"kind", "call"}, {"name", name}, {"arguments", args}}, ctx);
            };
            operations->add(std::move(op));
        }
        ToolGatewayOptions options;
        options.page_size = config.value("page_size", 20u);
        for (const auto& entry : config.value("documentation", Json::array())) {
            DocumentationLink link;
            link.id = entry.at("id"); link.title = entry.at("title"); link.uri = entry.at("uri");
            link.kind = entry.value("kind", "app"); link.format = entry.value("format", "link");
            link.mime_type = entry.value("mime_type", ""); link.description = entry.value("description", "");
            link.language = entry.value("language", ""); link.version = entry.value("version", "");
            options.documentation.push_back(link);
        }
        if (config.value("code_mode", false)) {
#ifdef CYMCP_HAS_CODE_MODE
            CodeModeOptions code_options;
            code_options.gateway = options;
            code = std::make_shared<CodeModeGateway>(operations, code_options, resources);
            exposed = code->tools();
#else
            throw Error("Unsupported", "Build with CYMCP_BUILD_CODE_MODE=ON for Code Mode");
#endif
        } else {
            gateway = std::make_shared<ToolGateway>(operations, options, resources);
            exposed = gateway->tools();
        }
    }
};
} // namespace
CC_API void cc_reply(void* target, const char* json) { *static_cast<std::string*>(target) = json; }
CC_API void cc_free(char* value) { delete[] value; }
CC_API unsigned cc_features() {
    unsigned features = 0;
#ifdef CYMCP_HAS_CODE_MODE
    features |= 1;
#endif
#if CYMCP_INSIGHT_ENABLED
    features |= 2;
#endif
    return features;
}
CC_API char* cc_create(const char* config, Callback cb, void** out) {
    *out = nullptr;
    return result([&] {
        auto host = std::make_unique<Host>(cb, parse_json(config, 16 * 1024 * 1024));
        auto catalogue = host->exposed->describe();
        *out = host.release();
        return catalogue;
    });
}
CC_API void cc_destroy(Host* host) { delete host; }
CC_API CallContext* cc_request(const char* principal, const char* id) {
    auto* ctx = new CallContext;
    ctx->principal = principal; ctx->request_id = id; ctx->transport_scope = principal;
    return ctx;
}
CC_API void cc_cancel(CallContext* ctx) { ctx->cancellation.cancel(); }
CC_API void cc_request_free(CallContext* ctx) { delete ctx; }
CC_API char* cc_invoke(Host* host, CallContext* ctx, const char* name, const char* arguments) {
    return result([&] {
        CYMCP_INSIGHT_SCOPE("ColabConnect/GatewayCall");
        return host->exposed->invoke(name, parse_json(arguments, 16 * 1024 * 1024), *ctx);
    });
}
// Metadata is registered immediately; the immutable snapshot is loaded only
// by an authorized read/grep. Discovery never invokes this callback.
CC_API char* cc_resource(Host* host, const char* uri, const char* mime, std::size_t size) {
    return result([&] {
        struct Snapshot { std::mutex mutex; std::shared_ptr<const std::string> body; };
        auto snapshot = std::make_shared<Snapshot>();
        std::string resource_uri = uri;
        Resource resource;
        resource.uri = uri; resource.name = "Application documentation"; resource.mime_type = mime;
        resource.size = size;
        resource.read = [host, snapshot, resource_uri](auto offset, auto length, const CallContext& ctx) {
            ctx.cancellation.check();
            std::lock_guard lock(snapshot->mutex);
            if (!snapshot->body)
                snapshot->body = std::make_shared<const std::string>(host->request(
                    {{"kind", "document"}, {"uri", resource_uri}}, ctx).get<std::string>());
            return snapshot->body->substr(offset, length);
        };
        host->resources->add(std::move(resource));
        return true;
    });
}
