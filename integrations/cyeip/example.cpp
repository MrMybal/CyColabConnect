#include "ColabConnect.h"
#include <cstdio>
#include <fstream>
#include <stdexcept>

template <class C>
typename C::Result call(cyeip::Runtime& rt, const typename C::Request& request) {
    auto result = rt.start<C>(request).wait();
    if (!result)
        throw std::runtime_error(result.error().describe());
    return std::move(result).value();
}

int main(int argc, char** argv) {
    if (argc < 3) {
        std::fprintf(stderr, "Usage: colabconnect-cyeip <ws://127.0.0.1:8420/cyeip> <token-file> [smoke]\n");
        return 2;
    }
    try {
        std::ifstream tokenFile(argv[2]);
        std::string token;
        std::getline(tokenFile, token);
        if (token.size() < 24)
            throw std::runtime_error("Cannot read the bridge token file");
        cyeip::Runtime runtime({.appId = std::string(colabconnect::bridgeAppId), .appVersion = "1.0.0"});
        colabconnect::connect(runtime, token, argv[1]);
        const auto status = call<colabconnect::Status>(runtime, {});
        std::printf("%s\n", status.json.c_str());
        if (argc >= 4 && std::string(argv[3]) == "smoke") {
            auto nb = call<colabconnect::CreateNotebook>(runtime, {.name = "CyEIP bridge example"});
            std::printf("notebook=%s\n", nb.notebookId.c_str());
            try {
                auto result = call<colabconnect::ExecuteCode>(runtime,
                    {.notebookId = nb.notebookId, .code = "print(6 * 7)"});
                std::printf("status=%s output=%s\n", result.status.c_str(), result.text.c_str());
                if (result.status != "ok" || result.text.find("42") == std::string::npos)
                    throw std::runtime_error("Unexpected code execution result");
                call<colabconnect::WriteFile>(runtime, {nb.notebookId, "content/cyeip-test.txt", "NDI="});
                auto file = call<colabconnect::ReadFile>(runtime, {nb.notebookId, "content/cyeip-test.txt"});
                if (file.base64 != "NDI=" || file.size != 2)
                    throw std::runtime_error("File round trip failed");
                call<colabconnect::ExecuteCode>(runtime, {.notebookId = nb.notebookId,
                    .code = "from pathlib import Path\nPath('content/cyeip-test.txt').unlink(missing_ok=True)\nPath('/content/cyeip-test.txt').unlink(missing_ok=True)"});
            } catch (...) {
                call<colabconnect::DisconnectRuntime>(runtime, {nb.notebookId, true});
                throw;
            }
            call<colabconnect::DisconnectRuntime>(runtime, {nb.notebookId, true});
            std::puts("CyEIP / Colab bridge OK");
        }
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }
}
