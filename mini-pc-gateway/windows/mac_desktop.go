package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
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
	if c.Token != "" && (!strings.HasPrefix(c.Token, "zfg_") || !segment.MatchString(c.Gateway) || !segment.MatchString(c.Site)) {
		return errors.New("请从管理页导入绑定站点的网关配置")
	}
	client := &http.Client{Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt)
	defer cancel()
	if mode == "mac-identify" {
		if c.Token == "" {
			return errors.New("请先导入网关配置")
		}
		id, err := identify(ctx, client, base, c)
		if err != nil {
			return err
		}
		fmt.Printf("云端已确认 %s / %s，权限：%s\n", id.Site, id.Gateway, strings.Join(id.Permissions, ", "))
		return nil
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
