#pragma once
#include <charconv>
#include <string_view>
namespace node::reliability {
// Plain HTTP is confined to an explicit RFC1918 address. DNS and redirects are
// intentionally excluded: the operator supplies the digest over a trusted path.
inline bool private_http(std::string_view url) {
    constexpr std::string_view scheme="http://";
    if(url.substr(0,scheme.size())!=scheme) return false;
    url.remove_prefix(scheme.size());
    const auto slash=url.find('/');
    if(slash==url.npos || url.find_first_of("@\\#\r\n\t ")!=url.npos) return false;
    auto host=url.substr(0,slash);
    auto numeric=[](std::string_view value, unsigned& out) {
        if(value.empty() || (value.size()>1 && value.front()=='0')) return false;
        auto result=std::from_chars(value.data(),value.data()+value.size(),out);
        return result.ec==std::errc{} && result.ptr==value.data()+value.size();
    };
    auto colon=host.find(':');
    if(colon!=host.npos) {
        unsigned port=0;
        if(!numeric(host.substr(colon+1),port) || !port || port>65535) return false;
        host=host.substr(0,colon);
    }
    unsigned octets[4]{};
    for(unsigned i=0;i<4;++i) {
        const auto dot=host.find('.');
        if((i==3)!=(dot==host.npos) || !numeric(host.substr(0,dot),octets[i]) || octets[i]>255) return false;
        if(i<3) host.remove_prefix(dot+1);
    }
    return octets[0]==10 || (octets[0]==192 && octets[1]==168) || (octets[0]==172 && octets[1]>=16 && octets[1]<=31);
}
}
