#pragma once

// ColabConnect bridge capability contracts, version 1.0 (CyEIP 0.1.0).
// Use a dedicated Runtime with bridgeAppId, independent of your product runtime.
#include <cyeip/Peer.h>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace colabconnect {
inline constexpr std::string_view bridgeAppId = "mrmybal.cycolabconnect";

struct Empty {};
struct JsonResult { std::string json; };
struct NotebookRequest { std::string notebookId; };
struct CreateRequest {
    std::string name;
    std::string accelerator = "NONE";
    bool highMem = false;
    std::vector<std::string> pipPackages;
    std::map<std::string, std::string> env;
    std::string setupCode;
};
struct CreateResult { std::string notebookId; };
struct CodeRequest {
    std::string notebookId;
    std::string code;
    double timeout = 3600;
};
struct ShellRequest {
    std::string notebookId;
    std::string command;
    double timeout = 3600;
};
struct ExecutionResult {
    std::string status;
    std::optional<int> executionCount;
    std::string text;
    std::string outputsJson;
};
struct DisconnectRequest { std::string notebookId; bool stopRuntime = true; };
struct FileRequest { std::string notebookId; std::string path; };
struct WriteFileRequest { std::string notebookId; std::string path; std::string base64; };
struct ReadFileResult { std::string base64; std::uint64_t size = 0; };

#define COLABCONNECT_CAPABILITY(Type, WireName, RequestType, ResultType) \
    struct Type { \
        static constexpr std::string_view name = WireName; \
        static constexpr cyeip::Version version = {1, 0}; \
        static constexpr cyeip::Shape shape = cyeip::Shape::unary; \
        using Request = RequestType; \
        using Result = ResultType; \
    }

COLABCONNECT_CAPABILITY(Status, "colab.status", Empty, JsonResult);
COLABCONNECT_CAPABILITY(ListNotebooks, "colab.notebook.list", Empty, JsonResult);
COLABCONNECT_CAPABILITY(CreateNotebook, "colab.notebook.create", CreateRequest, CreateResult);
COLABCONNECT_CAPABILITY(ExecuteCode, "colab.code.execute", CodeRequest, ExecutionResult);
COLABCONNECT_CAPABILITY(ExecuteShell, "colab.shell.execute", ShellRequest, ExecutionResult);
COLABCONNECT_CAPABILITY(ConnectRuntime, "colab.runtime.connect", NotebookRequest, JsonResult);
COLABCONNECT_CAPABILITY(DisconnectRuntime, "colab.runtime.disconnect", DisconnectRequest, JsonResult);
COLABCONNECT_CAPABILITY(RuntimeResources, "colab.runtime.resources", NotebookRequest, JsonResult);
COLABCONNECT_CAPABILITY(ReadFile, "colab.file.read", FileRequest, ReadFileResult);
COLABCONNECT_CAPABILITY(WriteFile, "colab.file.write", WriteFileRequest, JsonResult);
#undef COLABCONNECT_CAPABILITY

inline cyeip::peer::Peer& connect(cyeip::Runtime& runtime, const std::string& token,
                                 const std::string& url = "ws://127.0.0.1:8420/cyeip") {
    cyeip::peer::PeerOptions options;
    options.url = url;
    options.token = token;
    auto& peer = cyeip::peer::addPeer(runtime, "colab", std::move(options));
    for (const auto name : {Status::name, ListNotebooks::name, CreateNotebook::name,
            ExecuteCode::name, ExecuteShell::name, ConnectRuntime::name,
            DisconnectRuntime::name, RuntimeResources::name, ReadFile::name, WriteFile::name})
        runtime.setRoute(std::string(name), {"peer:colab", {}});
    return peer;
}
} // namespace colabconnect
