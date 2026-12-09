package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"time"
)

// The desktop passes configuration on its private stdin pipe. The first line is
// separate from the continuous approval protocol; keep the buffered reader.
type desktopSetup struct {
	Config    config
	Interface string
	Address   string
}

func sharedInterface(name, address string) bool {
	if !strings.HasPrefix(name, "bridge") || net.ParseIP(address).To4() == nil {
		return false
	}
	nic, err := net.InterfaceByName(name)
	if err != nil || nic.Flags&net.FlagUp == 0 {
		return false
	}
	addresses, err := nic.Addrs()
	if err != nil {
		return false
	}
	for _, a := range addresses {
		if ip, _, err := net.ParseCIDR(a.String()); err == nil && ip.String() == address {
			return true
		}
	}
	return false
}

func macDesktop(mode string) error {
	input := bufio.NewReaderSize(os.Stdin, 16384)
	line, err := input.ReadSlice('\n')
	if err != nil {
		return errors.New("无法读取桌面配置")
	}
	var setup desktopSetup
	if json.Unmarshal(line, &setup) != nil {
		return errors.New("桌面配置格式错误")
	}
	c := setup.Config
	base, err := endpoint(c.Server)
	if err != nil {
		return err
	}
	if c.Token != "" && !strings.HasPrefix(c.Token, "zfg_") {
		return errors.New("请填写以 zfg_ 开头的网关 Token")
	}
	client := &http.Client{Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt)
	defer cancel()
	if mode == "mac-identify" {
		return identifyDesktop(ctx, client, base, c, os.Stdout)
	}
	if c.Token != "" && (!segment.MatchString(c.Gateway) || !segment.MatchString(c.Site)) {
		return errors.New("请先验证 Token 绑定的网关和站点")
	}
	if !sharedInterface(setup.Interface, setup.Address) {
		return errors.New("所选共享网桥的地址已变化，请重新选择")
	}
	root, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	dir := filepath.Join(root, "ZhishaoEdge")
	if err = os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	return start(ctx, c, dir, net.JoinHostPort(setup.Address, "1883"), base+"telemetry", client, controls{input, os.Stdout}, fleet)
}

func identifyDesktop(ctx context.Context, client *http.Client, base string, c config, output io.Writer) error {
	if c.Token == "" {
		return errors.New("请先填写网关 Token")
	}
	id, err := identify(ctx, client, base, c)
	if err != nil {
		return err
	}
	if !segment.MatchString(id.Site) {
		return errors.New("此 Token 未绑定有效站点，请在管理页检查网关密钥")
	}
	return json.NewEncoder(output).Encode(id)
}
