class LeastConnections:
    """
    Load balancer that distributes requests to the server with the least number of active connections.
    """
    def __init__(self):
        self.servers = []
        self.active_connections = {}

    def add_server(self, server, start_value=0):
        """
        Add a server with an optional starting connection count.
        """
        if server not in self.servers:
            self.servers.append(server)
            self.active_connections[server] = start_value

    def remove_server(self, server):
        """
        Remove a server and its associated connection tracking.
        """
        if server in self.servers:
            self.servers.remove(server)
            self.active_connections.pop(server, None)

    def select_server(self):
        """
        Select the server with the least number of active connections.
        Increments the count for that server upon selection.
        """
        if not self.servers:
            return None

        selected = min(self.active_connections, key=self.active_connections.get)
        self.active_connections[selected] += 1
        return selected

    def update(self, server):
        """
        Decrease the active connection count for a server.
        """
        if server in self.active_connections and self.active_connections[server] > 0:
            self.active_connections[server] -= 1
