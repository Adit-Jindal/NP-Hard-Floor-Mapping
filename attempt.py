import logging
import time
# logging.basicConfig(level=logging.DEBUG)

wire_delay = None

class gate:
    def __init__(self):
        self.dim = (None, None)
        self.pins = {}
        self.inputPins = {}
        self.outputPins = {}
        self.coor = (0,0)
        self.label = None #String
        self.delay = None #int
        self.isPlaced = False
        self.isPartOf = set() #holds the clusters it is part of
        gate.onlyPrimaryOutput = True # True only if all its output pins are primary

class pin:
    def __init__(self, name, gate, x, y):
        self.label = name
        self.gate = gate
        self.x = x
        self.y = y
        self.clusterItIsIn = None
        self.vacant = True
        self.clustered = False
        self.connections = [] #list of all the pins it is connected to
        
    def coor(self):
        if not self.gate.isPlaced:
            return (0,0)
        return (self.gate.coor[0]+self.x, self.gate.coor[1]+self.y)

class cluster:
    def __init__(self):
        self.label = None
        self.pins = []
        self.length = None
        self.gatesSet = set()

def read_input(filename):
    gates = {} #key = str('g1') and value = gate instance

    with open(filename, 'r') as file:
        for line_num, line in enumerate(file, 1):
            parts = line.strip().split()
            if not parts:
                continue

            if parts[0].startswith('g'): #gate identification
                if len(parts)!=4:
                    raise ValueError(f"Invalid gate description, a dimension or delay missing")
                gate_name = parts[0]
                if gate_name in gates:
                    raise ValueError(f"Gate already defined, repeated declaration")
                width = int(parts[1])
                height = int(parts[2])
                delay = int(parts[3])
                gates[gate_name] = gate()
                gates[gate_name].dim = (width, height)
                gates[gate_name].delay = delay
                gates[gate_name].label = gate_name
                logging.debug(f"Defined gate {gate_name} at line {line_num}")

            elif parts[0] in ('pins', 'Pins'): #pins to a gate
                gate_name = parts[1]
                extremum = gates[gate_name].dim[0]
                if not gate_name.startswith('g'):
                    raise ValueError(f"Gate not specified for pins at line {line_num}")
                if gate_name not in gates:
                    raise ValueError(f"Gate does not exist yet, at line {line_num}")
                for i in range(2, len(parts), 2):
                    x, y = map(int, parts[i: i+2])
                    pin_name = 'p' + str(int(i/2))
                    pinInst = pin(pin_name, gates[gate_name], x, y)
                    gates[gate_name].pins[pin_name] = pinInst
                    if x==0:
                        gates[gate_name].inputPins[pin_name] = pinInst
                    elif x==extremum:
                        gates[gate_name].outputPins[pin_name] = pinInst
                    if len(gates[gate_name].inputPins)+len(gates[gate_name].outputPins)!=len(gates[gate_name].pins):
                        raise ValueError(f"Incorrect deifinition of pins for gate {gate_name} at line {line_num}")
                    logging.debug(f"Defined pin {pin_name} for gate {gate_name} at line {line_num}")

            elif parts[0]=='wire_delay': #Defining wire delay
                if len(parts)!=2:
                    raise ValueError(f"Wire delay definition incorrect at line {line_num}")
                global wire_delay
                wire_delay = int(parts[1])

            elif parts[0].startswith('w'): #Defining a wire
                if len(parts)!=3:
                    raise ValueError(f"Wrong definition of wire at line {line_num}")
                gate1, pin1 = parts[1].split('.', 1)
                gate2, pin2 = parts[2].split('.', 1)
                if gate1 not in gates or gate2 not in gates:
                    raise ValueError(f"Gate does not exist, at line {line_num}")
                if pin1 not in gates[gate1].pins or pin2 not in gates[gate2].pins:
                    raise ValueError(f"Pins do not exist at line {line_num}")

                gates[gate1].pins[pin1].connections.append(gates[gate2].pins[pin2])
                gates[gate1].pins[pin1].vacant = False
                gates[gate2].pins[pin2].connections.append(gates[gate1].pins[pin1])
                gates[gate2].pins[pin2].vacant = False

    return gates

def clustering(gates):
    """
    forms clusters of interconnected pins
    returns: list of all clusters.
    """
    def dfs(pin, visited, thisCluster):
        if not pin.clustered:
            logging.debug(f"starting dfs for a pin from gate {pin.gate.label}")
            pin.clustered = True
            pin.clusterItIsIn = thisCluster
            thisCluster.pins.append(pin)
            thisCluster.gatesSet.add(pin.gate.label)
            pin.gate.isPartOf.add(thisCluster)
            for connection in pin.connections:
                dfs(connection, visited, thisCluster)

    clusters = [] #list of cluster instances
    visited = set()
    for gate in gates.values():
        for pin in gate.pins.values():
            if pin.clustered:
                continue
            thisCluster = cluster()
            dfs(pin, visited, thisCluster)
            clusters.append(thisCluster)
            logging.debug(f"Found another cluster")
    return clusters

#  dp[next] = gate_delay + max(pin.cluster.length+dp[gate]) for pin in

def sorting(gates, cluster_list):
    cluster_list.sort(key=lambda x: len(x.gatesSet), reverse=True)
    logging.debug(f"Clusters list sorted successfully")
    for cluster in cluster_list:
        cluster.gatesList = sorted(cluster.gatesSet, key=lambda x: len(gates[x].isPartOf))
    logging.debug(f"All gates in all clusters sorted")
    return cluster_list

def arrange(gatesDict, cluster, x, y, x_posLimit, x_negLimit, y_posLimit, y_negLimit):
    def calcBoundingBox(maxX, minX, maxY, minY):
        return maxX-minX + maxY-minY

    minX_cl, maxX_cl, minY_cl, maxY_cl = float('inf'), float('-inf'), float('inf'), float('-inf')
    isFirst = True
    for pin in cluster.pins: #We find the extrema from the gates we have placed already from the cluster, in ABSOLUTE coordinates
        if not pin.gate.isPlaced:
            continue
        minX_cl = min(minX_cl, pin.coor()[0])
        maxX_cl = max(maxX_cl, pin.coor()[0])
        minY_cl = min(minY_cl, pin.coor()[1])
        maxY_cl = max(maxY_cl, pin.coor()[1])
        isFirst = False
    if isFirst:
        minX_cl, maxX_cl, minY_cl, maxY_cl = 0,0,0,0
    logging.debug(f"Updated the extrema of given cluster")
    clusterWire = calcBoundingBox(maxX_cl, minX_cl, maxY_cl, minY_cl)
    for gate_name in cluster.gatesList: # We iterate over all gates in the cluster in the sorted order
        gate = gatesDict[gate_name]
        if gate.isPlaced:
            continue
        minX_g, maxX_g, minY_g, maxY_g = gate.dim[0], 0, gate.dim[1], 0
        for pin in cluster.pins: #We find the extrema of the pins in the cluster on the said gate, in RELATIVE coordinates
            if pin not in gate.pins.values():
                continue
            minX_g = min(minX_g, pin.x)
            maxX_g = max(maxX_g, pin.x)
            minY_g = min(minY_g, pin.y)
            maxY_g = max(maxY_g, pin.y)
        logging.debug(f"Found extrema for gate {gate.label}")
        bestlength = float("inf")
        bestCoor = (0,0)
        #iterating over the top, horizontally, leftwards
        fixedY = x[x_posLimit][0]
        for i in range(x_posLimit, x_negLimit-gate.dim[0]-1, -1):
            fixedY = max(fixedY, x[i][0])
            gate.coor = (i, fixedY)
            length = calcBoundingBox(max(maxX_cl, gate.coor[0]+maxX_g), min(minX_cl, gate.coor[0]+minX_g), max(maxY_cl, gate.coor[1]+maxY_g), minY_cl)
            if bestlength>length:
                bestCoor = gate.coor
                bestlength = length
        #iterating over the bottom, horizontally, leftwards
        fixedY = x[x_posLimit][1]
        for i in range(x_posLimit, x_negLimit-gate.dim[0]-1, -1):
            fixedY = min(fixedY, x[i][1])
            gate.coor = (i, fixedY-gate.dim[1])
            length = calcBoundingBox(max(maxX_cl, gate.coor[0]+maxX_g), min(minX_cl, gate.coor[0]+minX_g), maxY_cl, min(minY_cl, gate.coor[1]+minY_g))
            if bestlength > length:
                bestCoor = gate.coor
                bestlength = length
        #iterating over the right edge, vertically, downwards
        fixedX = y[y_posLimit][0]
        for i in range(y_posLimit-1, y_negLimit-gate.dim[1], -1):
            fixedX = max(fixedX, y[i][0])
            gate.coor = (fixedX, i)
            length = calcBoundingBox(max(maxX_cl, gate.coor[0]+maxX_g), minX_cl, max(maxY_cl, gate.coor[1]+maxY_g), min(minY_cl, gate.coor[1]+minY_g))
            if bestlength > length:
                bestlength = length
                bestCoor = gate.coor
        #iterating over the left edge, vertically, downwards
        fixedX = y[y_posLimit][1]
        for i in range(y_posLimit-1, y_negLimit-gate.dim[1], -1):
            fixedX = min(fixedX, y[i][1])
            gate.coor = (fixedX-gate.dim[0], i)
            length = calcBoundingBox(maxX_cl, min(minX_cl, gate.coor[0]+minX_g), max(maxY_cl, gate.coor[1]+maxY_g), min(minY_cl, gate.coor[1]+minY_g))
            if bestlength > length:
                bestlength = length
                bestCoor = gate.coor
        gate.coor = bestCoor
        gate.isPlaced = True
        logging.debug(f"Gate {gate.label} placed successfully at ({gate.coor[0]},{gate.coor[1]})")
        minX_cl = min(minX_cl, gate.coor[0]+minX_g)
        maxX_cl = max(maxX_cl, gate.coor[0]+maxX_g)
        minY_cl = min(minY_cl, gate.coor[1]+minY_g)
        maxY_cl = max(maxY_cl, gate.coor[1]+maxY_g)
        if isFirst:
            minX_cl = minX_g+gate.coor[0]
            maxX_cl = maxX_g+gate.coor[0]
            minY_cl = minY_g+gate.coor[1]
            maxY_cl = maxY_g+gate.coor[1]            
        logging.debug(f"Cluster extrema updated")
        for i in range(gate.coor[0], gate.coor[0]+gate.dim[0], 1):
            x[i] = (max(x[i][0], gate.coor[1]+gate.dim[1]), min(x[i][1], gate.coor[1]))
        for i in range(gate.coor[1], gate.coor[1]+gate.dim[1], 1):
            y[i] = (max(y[i][0], gate.coor[0]+gate.dim[0]), min(y[i][1], gate.coor[0]))
        x_posLimit = max(x_posLimit, gate.coor[0]+gate.dim[0])
        x_negLimit = min(x_negLimit, gate.coor[0])
        y_posLimit = max(y_posLimit, gate.coor[1]+gate.dim[1])
        y_negLimit = min(y_negLimit, gate.coor[1])
        clusterWire = bestlength
        logging.debug(f"Arrays and limits updated")

    return  x_posLimit, x_negLimit, y_posLimit, y_negLimit, clusterWire

def dp(thisgate, dpArray):
    if dpArray[thisgate.label][2]:
        logging.debug(f"Gate had been traversed already, {thisgate.label}")
        return dpArray[thisgate.label][0], dpArray[thisgate.label][1]

    best = 0
    for oppin in thisgate.outputPins.values():
        for nextpin in oppin.connections:
            current_value = dp(nextpin.gate, dpArray)[0]
            if current_value > best:
                best = current_value
    if best==0: #Dead end
        dpArray[thisgate.label] = [0, None, True]
        logging.debug(f"This gate is a dead end, {thisgate.label}")
        return 0, None

    best = 0
    bestOppin = None
    bestNextpin = None
    for oppin in thisgate.outputPins.values():
        for nextpin in oppin.connections:
            current_value = dp(nextpin.gate, dpArray)[0] + oppin.clusterItIsIn.length
            if current_value > best:
                best = current_value
                bestOppin = oppin
                bestNextpin = nextpin
    logging.debug(f"Best way forward is through {bestOppin.gate.label+'.'+bestOppin.label} to {bestNextpin.gate.label+'.'+bestNextpin.label}")
    netPath = bestOppin.gate.label+'.'+bestOppin.label+' '+bestNextpin.gate.label+'.'+bestNextpin.label+' '+dp(bestNextpin.gate, dpArray)[1]
    pathDelay = thisgate.delay + best
    dpArray[thisgate.label] = [pathDelay, netPath, True]
    return pathDelay, netPath
    
def write_output(output, gates_dict, boxX, boxY, bestPath, best):
    try:
        with open(output, 'w') as file:
            file.write(f"bounding_box {boxX} {boxY}\n")
            file.write(f"critical_path {bestPath}\n")
            file.write(f"critical_path_delay {best}\n")
            for gate_name in sorted(gates_dict.keys(), key=lambda x: int(x[1:])):
                file.write(f"{gate_name} {gates_dict[gate_name].coor[0]} {gates_dict[gate_name].coor[1]}\n")
        logging.info(f"Output written to {output}")
    except:
        raise ValueError(f"Failed to write output to {output}")

def main():
    input = "input.txt"
    output = "output.txt"
    primaryInput = []
    gates_dict = read_input(input)
    global wire_delay

    # CLUSTERING AND PLACEMENT OF GATES
    clusters_list = clustering(gates_dict)
    clusters_list = sorting(gates_dict, clusters_list)
    x_array, y_array = ([(0,0) for _ in range(2*(10**5))], [(0,0) for _ in range(2*(10**5))]) # (max, min)
    placementEnd_x_pos, placementEnd_x_neg, placementEnd_y_pos, placementEnd_y_neg = 0,0,0,0
    for cluster in clusters_list:
        placementEnd_x_pos, placementEnd_x_neg, placementEnd_y_pos, placementEnd_y_neg, manhDist= arrange(gates_dict, cluster, x_array, y_array, placementEnd_x_pos, placementEnd_x_neg, placementEnd_y_pos, placementEnd_y_neg)
        cluster.length  = manhDist * wire_delay

    # SHIFTING PLACED GATES TO THE FIRST QUADRANT FOR POSITIVE COORDINATES
    leftmostGate = min(gate.coor[0] for gate in gates_dict.values())
    bottommostGate = min(gate.coor[1] for gate in gates_dict.values())
    boxX, boxY = max(gate.coor[0]+gate.dim[0] for gate in gates_dict.values())-leftmostGate, max(gate.coor[1]+gate.dim[1] for gate in gates_dict.values())-min(gate.coor[1] for gate in gates_dict.values())
    for gate in gates_dict.values(): #Setting the entire arrangement in the first quadrant
        gate.coor = (gate.coor[0]-leftmostGate, gate.coor[1]-bottommostGate)
    
    # FINDING THE PRIMARY INPUT PINS AND GATES WITH PRIMARY OUTPUT PINS ALONE
    # pincount=0
    for gate in gates_dict.values():
        for pin in gate.inputPins.values():
            # pincount += 1
            if pin.vacant:
                primaryInput.append(pin)
        for pin in gate.outputPins.values():
            # pincount += 1
            if not pin.vacant:
                gate.onlyPrimaryOutput = False
                break

    # USING DP TO FIND THE LARGEST PATH IN THE SETUP
    best = 0
    bestPath = None
    for primInpPin in primaryInput:
        dpArray = {key: [0, None, False] for key in gates_dict}
        for key in gates_dict:
            if gates_dict[key].onlyPrimaryOutput:
                dpArray[key] = [gates_dict[key].delay, gates_dict[key].label+'.'+next(iter(gates_dict[key].outputPins)), True]
        pathDelay, netPath = dp(primInpPin.gate, dpArray)
        if pathDelay > best:
            best = pathDelay
            bestPath = primInpPin.gate.label+'.'+primInpPin.label+' '+netPath

    # WRITING THE FINAL OUTPUT IN THE TEXT FILE
    write_output(output, gates_dict, boxX, boxY, bestPath, best)
    # print(pincount)

if __name__=="__main__":
    start_time = time.time()
    main()
    end_time = time.time()
    print("Time taken: ", end_time-start_time, "\n")