class LeastConnections:
    """
    Load balancer that distributes requests to the server with the least number of active connections.
    """
    def __init__(self):
        self.servers = []
        self.active_connections = {}

    def add_server(self, server, start_value=0):

        self.servers.append(server)
        self.active_connections[server] = start_value

    def remove_server(self, server):

        self.servers.remove(server)
        del self.active_connections[server]

    def select_server(self):

        if not self.servers:
            return None

        min_conn = min(self.n, key = self.n.get)
        self.n[min_conn] += 1
        return min_conn
    
    def update(self, server):
        if server in self.active_connections and self.active_connections[server] > 0:
            self.active_connections[server] -= 1
