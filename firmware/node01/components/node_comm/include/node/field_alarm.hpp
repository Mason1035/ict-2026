#pragma once

#include <array>
#include <cstring>
#include <string_view>

namespace node::comm::field_alarm {

using Token = std::array<char, 33>;

inline Token parse_mute(std::string_view message) {
    constexpr std::string_view prefix = "MUTE ";
    if (message.size() != prefix.size() + 32 || message.substr(0, prefix.size()) != prefix)
        return {};
    const auto token = message.substr(prefix.size());
    if (token.find_first_not_of("0123456789abcdef") != std::string_view::npos) return {};
    Token result{};
    std::memcpy(result.data(), token.data(), token.size());
    return result;
}

inline bool can_mute(const Token& current, const Token& requested, bool sounding_episode) {
    return sounding_episode && current[0] && current == requested;
}

} // namespace node::comm::field_alarm
