## About

This is an addon for [qToggleServer](https://github.com/qtoggle/qtoggleserver).

It provides a driver for ports whose values are backed by system commands.


## Install

Install the `qtoggleserver-cmdline` package as shown in
[Add-ons](https://github.com/qtoggle/qtoggleserver/wiki/Add-ons#installation), then restart qToggleServer.


## Usage

In qToggleServer, open _Peripherals_, choose _Add Peripheral_ and pick _Command Line_ as the driver. The form
describes each field. See [Peripheral Drivers](https://github.com/qtoggle/qtoggleserver/wiki/Peripheral-Drivers) for
more.


## Reading Values

The _Read Command_ runs at each poll. Without one, ports only show what was written to them.

If there is an _Output Pattern_, the output of the command is matched against it:

 * If the output doesn't match, all ports become unavailable.
 * Each group of the pattern gives the value of one port, in the order of the ports. If the pattern has no groups, the
   entire output gives the value of all ports.
 * For boolean ports, the text `true` (in any case) and any number other than zero mean `true`.
 * For number ports, the text is converted to a number.

Without an _Output Pattern_, the exit code gives the values. For boolean ports, `0` means `true` and anything else means
`false`. Number ports show the exit code itself.


## Writing Values

The _Write Command_ runs each time a port is written. Without one, all ports are read-only.

The command gets the values of all ports, not only of the one that changed. They come as environment variables, named
after the port ids. Characters other than letters, digits, `_` and `-` become `_`. Booleans are `0` and `1`.


## Example

Paste this into the _JSON_ view of the form:

``` json
{
    "name": "my_command",
    "driver": "qtoggleserver.cmdline.CommandLine",
    "params": {
        "read_command": "/path/to/read-script",
        "output_regexp": "^(.*) (.*)$",
        "write_command": "/path/to/write-script \"${my_port1}\" \"${my_port2}\"",
        "ports": [
            {"id": "my_port1", "type": "boolean"},
            {"id": "my_port2", "type": "number"}
        ],
        "timeout": 5
    }
}
```
